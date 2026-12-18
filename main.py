"""
Rotina "Candidatura Automática Completa": coleta vagas do turno, descarta as já registradas
(banco local + planilha), calcula o score, prepara currículo/carta/status para as compatíveis,
registra na planilha e gera o relatório do turno.

Uso:
    python main.py                 # turno escolhido pelo horário atual
    python main.py --turno diario  # força um turno de config/rotina.yaml
    python main.py --abrir         # abre o relatório ao final
"""

import argparse
import random
import threading
import time
import webbrowser
from datetime import datetime

import yaml
from dotenv import load_dotenv

from collectors import _comum, ats, google_jobs, gupy, programathor, rss_feeds
from collectors.descricao import buscar_descricao
from matching.scoring import calcular_match, carregar_perfil
from rotina import melhorias
from rotina.candidatura import STATUS_PRONTA, STATUS_REVISAR, horas_desde_publicacao, preparar
from rotina.planilha import PlanilhaExcel, abrir_planilha, chave_link
from rotina.notificacao import avisar_resultado_turno
from rotina.relatorio import gerar_relatorio, salvar_relatorio
from rotina.caminhos import RAIZ
from storage.db import conectar, listar_pendentes_planilha, marcar_registradas_planilha, salvar_vaga

load_dotenv()

CONFIG_PATH = RAIZ / "config" / "rotina.yaml"
TIMEOUT_PADRAO = 60
TIMEOUT_HTML = 150
# Vagas sem descrição com score (só pelo título) a partir deste valor têm a descrição buscada pelo link.
SCORE_PARA_BUSCAR_DESCRICAO = 35
MAX_DESCRICOES_POR_EXECUCAO = 40  # ~6 s cada; limita o tempo extra da rotina a uns 4-5 minutos


def carregar_config() -> dict:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def escolher_turno(config: dict, forcado: str | None) -> str:
    if forcado:
        return forcado
    # Pega o último turno cujo horário já passou.
    agora = datetime.now().strftime("%H:%M")
    turnos = sorted(config["turnos"].items(), key=lambda item: item[1]["horario"])
    escolhido = turnos[0][0]
    for nome, dados in turnos:
        if agora >= dados["horario"]:
            escolhido = nome
    return escolhido


def _termos_rotativos(termos: list[str], limite: int) -> list[str]:
    # Fontes com cota recebem só alguns termos por execução; a janela gira a cada dia para que,
    # ao longo das semanas, todos os termos passem por elas.
    if len(termos) <= limite:
        return termos
    inicio = datetime.now().timetuple().tm_yday % len(termos)
    return [termos[(inicio + i) % len(termos)] for i in range(limite)]


def _coletar_com_timeout(coletar_fn, nome: str, timeout: int) -> list[dict] | None:
    """
    Roda o coletor numa thread daemon com prazo máximo. Protege contra fontes que travam
    indefinidamente (ex.: handshake TLS que nunca retorna por causa de antivírus/firewall)
    sem derrubar a rotina. Devolve None quando a fonte falhou.
    """
    resultado: list[dict] = []
    erro: list[Exception] = []

    def alvo():
        try:
            resultado.extend(coletar_fn())
        except Exception as e:
            erro.append(e)

    thread = threading.Thread(target=alvo, daemon=True)
    thread.start()
    thread.join(timeout)

    if thread.is_alive():
        print(f"[{nome}] excedeu {timeout}s sem responder (rede/firewall?) — pulando esta fonte")
        return None
    if erro:
        print(f"[{nome}] erro na coleta: {erro[0]}")
        return None
    return resultado


def _plano_de_coleta(turno_cfg: dict, config: dict) -> dict:
    termos = turno_cfg.get("termos", []) + (turno_cfg.get("termos_afirmativos") or [])
    # Buscas no Google Jobs limitadas para caber na cota gratuita da SerpApi (ver rotina.yaml).
    termo_google = _termos_rotativos(termos, config.get("buscas_google_por_execucao", 1))
    return {
        "gupy": (lambda: gupy.coletar(termos, config.get("estado")), TIMEOUT_HTML),
        "google_jobs": (lambda: google_jobs.coletar(termo_google), TIMEOUT_PADRAO),
        "programathor": (lambda: programathor.coletar(), TIMEOUT_HTML),
        "rss": (lambda: rss_feeds.coletar(), TIMEOUT_PADRAO),
        "ats": (lambda: ats.coletar(), TIMEOUT_HTML),
    }


def coletar(turno_cfg: dict, config: dict) -> tuple[list[dict], list[str]]:
    plano = _plano_de_coleta(turno_cfg, config)
    vagas, falhas = [], []
    for fonte in turno_cfg.get("fontes", []):
        if fonte not in plano:
            print(f"[{fonte}] desativado")
            continue
        coletar_fn, timeout = plano[fonte]
        coletadas = _coletar_com_timeout(coletar_fn, fonte, timeout)
        if coletadas is None:
            falhas.append(fonte)
            continue
        print(f"[{fonte}] {len(coletadas)} vagas coletadas")
        vagas.extend(coletadas)
    return vagas, falhas


def filtrar_ja_vistas_e_antigas(vagas: list[dict], links_planilha: set[str], config: dict) -> list[dict]:
    limite_horas = config.get("dias_max_publicacao", 10) * 24
    vistas: set[str] = set()
    filtradas = []
    for vaga in vagas:
        chave = chave_link(vaga.get("url") or "")
        if chave and (chave in links_planilha or chave in vistas):
            continue
        horas = horas_desde_publicacao(vaga)
        if horas is not None and horas > limite_horas:
            continue
        if chave:
            vistas.add(chave)
        filtradas.append(vaga)
    return filtradas


def processar(vagas: list[dict], perfil: dict, config: dict, turno: str) -> tuple[int, list[dict]]:
    """Calcula score, prepara a candidatura e grava. Devolve (novas analisadas, novas com status)."""
    conn = conectar()
    analisadas, com_status = 0, []
    descricoes_buscadas = 0
    for vaga in vagas:
        vaga = {**vaga, "titulo": (vaga.get("titulo") or "").strip(), "empresa": (vaga.get("empresa") or "").strip()}
        score = calcular_match(vaga, perfil)
        # Vagas que chegam sem descrição e já parecem boas pelo título: busca a descrição
        # completa pelo link e recalcula, para o score e os filtros eliminatórios usarem o texto real.
        if (not (vaga.get("descricao") or "").strip() and score >= SCORE_PARA_BUSCAR_DESCRICAO
                and descricoes_buscadas < MAX_DESCRICOES_POR_EXECUCAO):
            if descricoes_buscadas:
                time.sleep(random.uniform(4.0, 8.0))
            descricoes_buscadas += 1
            texto = buscar_descricao(vaga.get("url", ""))
            if len(texto) >= 200:
                vaga["descricao"] = texto
                score = calcular_match(vaga, perfil)
        preparada = preparar(vaga, score, perfil, config, turno)
        if salvar_vaga(conn, preparada, score) is None:
            continue  # já estava no histórico local
        analisadas += 1
        if preparada["status"]:
            com_status.append({**preparada, "score": score})
    conn.close()
    if descricoes_buscadas:
        print(f"[descrição] {descricoes_buscadas} vagas sem descrição tiveram a descrição buscada pelo link")
    return analisadas, com_status


def registrar_na_planilha(
    planilha: PlanilhaExcel, conn, links_planilha: set[str], resumo: dict, lacunas: list[dict], total_alvo: int,
    checklist: list[dict],
) -> bool:
    """
    Só marca as vagas como registradas depois que a planilha foi salva; se algo falhar (ex.:
    arquivo aberto no Excel), elas ficam pendentes para o próximo turno.
    """
    pendentes = listar_pendentes_planilha(conn)
    novas = [v for v in pendentes if chave_link(v.get("url") or "") not in links_planilha]
    try:
        planilha.registrar_candidaturas(novas)
        planilha.atualizar_melhorias(lacunas, total_alvo, checklist)
        planilha.registrar_execucao(resumo)
        planilha.salvar()
    except PermissionError:
        print(f"[planilha] {planilha.url} está aberta no Excel; feche-a — as vagas ficam pendentes para o próximo turno")
        return False
    except Exception as erro:
        print(f"[planilha] falha ao gravar ({erro}); as vagas ficam pendentes para o próximo turno")
        return False
    marcar_registradas_planilha(conn, [v["id"] for v in pendentes])
    print(f"[planilha] {len(novas)} candidaturas registradas")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--turno", help="força um turno definido em config/rotina.yaml")
    parser.add_argument("--abrir", action="store_true", help="abre o relatório ao final")
    parser.add_argument(
        "--reenviar-planilha",
        action="store_true",
        help="regrava todo o histórico de candidaturas na planilha (ex.: se o arquivo foi apagado)",
    )
    args = parser.parse_args()
    if args.reenviar_planilha:
        conn = conectar()
        conn.execute("UPDATE vagas SET registrada_planilha = 0 WHERE COALESCE(status, '') != ''")
        conn.commit()
        conn.close()

    inicio = datetime.now()
    config = carregar_config()
    perfil = carregar_perfil()
    if args.turno and args.turno not in config["turnos"]:
        parser.error(f"turno '{args.turno}' não existe; opções: {', '.join(config['turnos'])}")
    turno = escolher_turno(config, args.turno)
    turno_cfg = config["turnos"][turno]
    print(f"=== {config['nome_rotina']} ===")
    print(f"Turno: {turno} ({turno_cfg['foco']}) — início {inicio:%d/%m/%Y %H:%M:%S}")

    # 1. Verificação prévia: links já registrados na planilha (o banco local cobre o resto).
    planilha = abrir_planilha()
    links_planilha = planilha.links_registrados()
    print(f"Planilha: {planilha.descricao} — {len(links_planilha)} vagas já registradas")

    # 2. Varredura — com parada antecipada: cada busca para ao chegar nas vagas já conhecidas
    # (banco + planilha) ou mais antigas que dias_max_publicacao (ver collectors/_comum.py).
    conn = conectar()
    conhecidas = {chave_link(u) for (u,) in conn.execute("SELECT url FROM vagas WHERE url IS NOT NULL AND url != ''")}
    conn.close()
    conhecidas |= links_planilha
    _comum.configurar_parada(conhecidas, config.get("dias_max_publicacao", 10) * 24, chave_link)
    coletadas, falhas = coletar(turno_cfg, config)
    candidatas = filtrar_ja_vistas_e_antigas(coletadas, conhecidas, config)
    print(f"Coletadas: {len(coletadas)} | após anti-repetição e filtro de data: {len(candidatas)}"
          f" | buscas encerradas cedo ao chegar nas antigas: {_comum.buscas_interrompidas}")

    # 3. Triagem e preparação
    analisadas, com_status = processar(candidatas, perfil, config, turno)
    prontas = [v for v in com_status if v["status"] == STATUS_PRONTA]
    revisar = [v for v in com_status if v["status"] == STATUS_REVISAR]
    print(f"Novas analisadas: {analisadas} | prontas para envio: {len(prontas)} | revisar: {len(revisar)}")
    for vaga in com_status:
        if vaga["status"] == "Descartada":
            print(f"  descartada — {vaga['observacoes']}: {vaga['empresa']} | {vaga['titulo']}")

    # 4. Registro (inclui pendências de execuções anteriores que falharam ao gravar na planilha)
    conn = conectar()
    lacunas, total_alvo = melhorias.analisar_lacunas(conn, perfil)
    checklist = melhorias.carregar_checklist()
    melhorias.gerar_markdown(lacunas, total_alvo, checklist)

    resumo = {
        "data": inicio.strftime("%d/%m/%Y %H:%M"),
        "turno": turno,
        "foco": turno_cfg["foco"],
        "coletadas": len(coletadas),
        "analisadas": analisadas,
        "prontas": len(prontas),
        "revisar": len(revisar),
        "meta_analisar": config["meta"]["analisar"],
        "meta_selecionar": config["meta"]["selecionar"],
        "falhas": falhas,
    }
    if not registrar_na_planilha(planilha, conn, links_planilha, resumo, lacunas, total_alvo, checklist):
        resumo["falhas"].append(f"planilha ({planilha.descricao}) — candidaturas guardadas para o próximo turno")
    conn.close()

    # 5. Relatório
    texto = gerar_relatorio(resumo, prontas, melhorias.principais_lacunas(lacunas), planilha.url)
    caminho_relatorio = salvar_relatorio(texto)
    avisar_resultado_turno(prontas, revisar, planilha.caminho)
    print("\n" + texto + "\n")
    print(f"Relatório salvo em: {caminho_relatorio}")
    print(f"=== finalizado em {datetime.now() - inicio} ===")

    if args.abrir:
        webbrowser.open(caminho_relatorio.as_uri())


if __name__ == "__main__":
    main()
