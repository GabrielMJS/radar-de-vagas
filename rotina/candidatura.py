"""
Preparação da candidatura: categoria da vaga, currículo, carta de apresentação, status e
observações. A carta é montada por template (sem API de LLM), com a empresa, o cargo, as
tecnologias da vaga que batem com o perfil e a experiência mais relevante.
"""

from datetime import datetime, timezone

from matching.eliminatorios import motivo_eliminacao
from matching.scoring import (
    normalizar_titulo,
    MODALIDADE_FORA,
    MODALIDADE_INDEFINIDA,
    avaliar_modalidade,
    contem_algum,
    contem_termo,
)
from rotina.caminhos import RAIZ
from storage.db import normalizar_texto

STATUS_PRONTA = "Pronta para envio"
STATUS_DESCARTADA = "Descartada"
STATUS_REVISAR = "Revisar manualmente"

CATEGORIA_DESENVOLVIMENTO = "desenvolvimento"
CATEGORIA_APLICACOES_DADOS = "aplicacoes_dados"
CATEGORIA_INFRA = "infraestrutura"

TERMOS_APLICACOES_DADOS = ["aplicações", "automação", "automações", "integração", "BI", "dados", "sistemas"]
MAX_TECHS_NA_CARTA = 4
EMPRESAS_ANONIMAS = {"", "empresa confidencial", "confidencial", "cliente"}


def classificar_categoria(vaga: dict, perfil: dict) -> str:
    titulo = normalizar_titulo(vaga.get("titulo") or "")
    cargos = perfil.get("cargos_prioritarios", {})
    if contem_algum(titulo, cargos.get("tier1", [])):
        return CATEGORIA_DESENVOLVIMENTO
    if contem_algum(titulo, cargos.get("tier3", [])):
        return CATEGORIA_INFRA
    if contem_algum(titulo, TERMOS_APLICACOES_DADOS):
        return CATEGORIA_APLICACOES_DADOS
    return CATEGORIA_DESENVOLVIMENTO


def escolher_curriculo(categoria: str, config: dict) -> str:
    """Currículo da categoria da vaga; cai no padrão se a variação não existir."""
    curriculos = config.get("curriculos", {})
    especifico = curriculos.get(categoria)
    if especifico and (RAIZ / especifico).exists():
        return especifico
    return curriculos.get("padrao", "")


def _techs_em_comum(vaga: dict, perfil: dict) -> list[str]:
    """Tecnologias do perfil citadas na vaga, na ordem de preferência de `techs_destaque`."""
    texto = normalizar_texto(f"{vaga.get('titulo', '')} {vaga.get('descricao', '')}")
    encontradas: list[str] = []
    for tech in perfil["candidato"].get("techs_destaque", []):
        repetida = any(normalizar_texto(tech) in normalizar_texto(t) for t in encontradas)
        if contem_termo(texto, tech) and not repetida:
            encontradas.append(tech)
        if len(encontradas) == MAX_TECHS_NA_CARTA:
            break
    return encontradas


def _listar(itens: list[str]) -> str:
    return itens[0] if len(itens) == 1 else f"{', '.join(itens[:-1])} e {itens[-1]}"


def gerar_carta(vaga: dict, categoria: str, perfil: dict) -> str:
    """Monta a carta com os textos de `perfil["candidato"]`; nada é inventado pelo programa."""
    candidato = perfil["candidato"]
    empresa = (vaga.get("empresa") or "").strip()
    anonima = normalizar_texto(empresa) in EMPRESAS_ANONIMAS
    cargo = (vaga.get("titulo") or "").strip()
    techs = _techs_em_comum(vaga, perfil)

    saudacao = "Prezada equipe de recrutamento," if anonima else f"Prezada equipe de recrutamento da {empresa},"
    time_destino = "o time de vocês" if anonima else f"o time da {empresa}"
    experiencias = candidato.get("experiencia", {})
    paragrafos = [
        saudacao,
        f"Tenho grande interesse na vaga de {cargo} e acredito que minha trajetória se encaixa no que "
        f"vocês buscam. {candidato['apresentacao'].strip()}",
        (experiencias.get(categoria) or experiencias.get(CATEGORIA_DESENVOLVIMENTO) or "").strip(),
        f"Entre os requisitos da vaga, tenho experiência prática com {_listar(techs)}." if techs else "",
        f"Ficarei feliz em conversar e mostrar como posso contribuir com {time_destino}. Agradeço a atenção.",
        f"Atenciosamente,\n{candidato['nome']}\n{candidato['contato']}",
    ]
    return "\n\n".join(p for p in paragrafos if p)


def horas_desde_publicacao(vaga: dict) -> float | None:
    bruto = vaga.get("data_publicacao") or ""
    if not bruto:
        return None
    try:
        data = datetime.fromisoformat(bruto.replace("Z", "+00:00"))
    except ValueError:
        return None
    if data.tzinfo is None:
        data = data.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - data).total_seconds() / 3600


def definir_status(score: int, config: dict) -> str:
    if score >= config.get("score_minimo", 55):
        return STATUS_PRONTA
    if score >= config.get("score_revisao_manual", 45):
        return STATUS_REVISAR
    return ""


def montar_observacoes(vaga: dict, modalidade: str, config: dict) -> str:
    obs = [modalidade]
    horas = horas_desde_publicacao(vaga)
    if horas is not None:
        prazo = config.get("horas_prioridade", 72)
        quando = f"há {int(horas)}h" if horas < 48 else f"há {int(horas // 24)} dias"
        obs.append(f"Publicada {quando}" + (" (prioridade)" if horas <= prazo else ""))
    if modalidade == MODALIDADE_INDEFINIDA:
        obs.append("Confirmar modalidade/local na vaga")
    if not (vaga.get("descricao") or "").strip():
        obs.append("Sem descrição na busca: confirmar requisitos")
    return " | ".join(obs)


def preparar(vaga: dict, score: int, perfil: dict, config: dict, turno: str) -> dict:
    """Completa a vaga com modalidade, status e, se selecionada, currículo, carta e observações."""
    modalidade = avaliar_modalidade(vaga, perfil)
    status = definir_status(score, config)
    vaga = {**vaga, "modalidade": modalidade, "status": status, "turno": turno}
    # Só vagas que passariam pelo score: o descarte fica no banco, com o motivo.
    if status:
        motivo = "presencial/híbrido fora da região" if modalidade == MODALIDADE_FORA else motivo_eliminacao(vaga, perfil)
        if motivo:
            vaga["status"] = STATUS_DESCARTADA
            vaga["observacoes"] = f"Filtro: {motivo}"
            return vaga
    if not status or modalidade == MODALIDADE_FORA:
        vaga["status"] = ""
        return vaga

    categoria = classificar_categoria(vaga, perfil)
    vaga["curriculo"] = escolher_curriculo(categoria, config)
    vaga["carta"] = gerar_carta(vaga, categoria, perfil)
    vaga["observacoes"] = montar_observacoes(vaga, modalidade, config)
    return vaga
