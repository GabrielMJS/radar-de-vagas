"""
Área "O que melhorar no currículo": cruza as habilidades pedidas nas vagas do seu alvo
(últimos 30 dias no histórico) com o perfil, e junta com o checklist manual de ações.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from matching.scoring import contem_algum, contem_termo, normalizar_titulo
from rotina.caminhos import RAIZ, arquivo_pessoal
from storage.db import listar_vagas_recentes, normalizar_texto

SKILLS_PATH = RAIZ / "config" / "skills_mercado.yaml"
MARKDOWN_PATH = RAIZ / "output" / "melhorias_curriculo.md"

JANELA_DIAS = 30
TAMANHO_MINIMO_DESCRICAO = 80  # cards sem descrição real distorceriam as porcentagens
FREQUENCIA_MINIMA_LACUNA = 0.05


def _carregar_yaml(caminho: Path) -> dict:
    with open(caminho, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _vaga_do_alvo(vaga: dict, perfil: dict) -> bool:
    titulo = normalizar_titulo(vaga.get("titulo") or "")
    cargos = perfil.get("cargos_prioritarios", {})
    todos_cargos = cargos.get("tier1", []) + cargos.get("tier2", []) + cargos.get("tier3", [])
    return (
        contem_algum(titulo, todos_cargos)
        and not contem_algum(titulo, perfil.get("termos_senioridade_excessiva", []))
        and not contem_algum(titulo, perfil.get("termos_nivel_indesejado", []))
        and len(vaga.get("descricao") or "") >= TAMANHO_MINIMO_DESCRICAO
    )


def _texto_perfil(perfil: dict) -> str:
    techs = [t for categoria in perfil.get("stack", {}).values() for t in categoria]
    return normalizar_texto(" ".join(techs))


def analisar_lacunas(conn, perfil: dict) -> tuple[list[dict], int]:
    """Devolve (habilidades ordenadas por frequência nas vagas do alvo, total de vagas analisadas)."""
    desde = (datetime.now(timezone.utc) - timedelta(days=JANELA_DIAS)).isoformat()
    vagas = [v for v in listar_vagas_recentes(conn, desde) if _vaga_do_alvo(v, perfil)]
    if not vagas:
        return [], 0

    textos = [normalizar_texto(f"{v['titulo']} {v['descricao']}") for v in vagas]
    perfil_texto = _texto_perfil(perfil)

    resultado = []
    for skill in _carregar_yaml(SKILLS_PATH).get("skills", []):
        termos = skill["termos"]
        qtd = sum(1 for texto in textos if contem_algum(texto, termos))
        if qtd == 0:
            continue
        no_perfil = skill.get("status_manual") or (
            "Sim" if any(contem_termo(perfil_texto, t) for t in termos) else "Não"
        )
        resultado.append(
            {
                "habilidade": skill["nome"],
                "vagas": qtd,
                "frequencia": qtd / len(vagas),
                "no_perfil": no_perfil,
                "sugestao": skill.get("sugestao", ""),
            }
        )

    resultado.sort(key=lambda r: r["vagas"], reverse=True)
    return resultado, len(vagas)


def principais_lacunas(lacunas: list[dict], limite: int = 5) -> list[dict]:
    return [
        l for l in lacunas
        if not l["no_perfil"].startswith("Sim") and l["frequencia"] >= FREQUENCIA_MINIMA_LACUNA
    ][:limite]


def carregar_checklist() -> list[dict]:
    return _carregar_yaml(arquivo_pessoal("melhorias_curriculo")).get("acoes", [])


def gerar_markdown(lacunas: list[dict], total_vagas: int, checklist: list[dict]) -> Path:
    linhas = [
        "# O que melhorar no currículo",
        "",
        f"_Atualizado em {datetime.now():%d/%m/%Y %H:%M} — base: {total_vagas} vagas do seu alvo nos últimos {JANELA_DIAS} dias._",
        "",
        "## Lacunas mais pedidas pelas vagas",
        "",
        "| Habilidade | % das vagas | Você tem? | Como fechar a lacuna |",
        "|---|---|---|---|",
    ]
    for l in principais_lacunas(lacunas, limite=10):
        linhas.append(f"| {l['habilidade']} | {l['frequencia']:.0%} ({l['vagas']}) | {l['no_perfil']} | {l['sugestao']} |")
    linhas += [
        "",
        "## Habilidades suas mais valorizadas",
        "",
        ", ".join(f"{l['habilidade']} ({l['frequencia']:.0%})" for l in lacunas if l["no_perfil"].startswith("Sim"))[:1000] or "-",
        "",
        "## Checklist de ações",
        "",
        "| Prioridade | Ação | Status | Detalhe |",
        "|---|---|---|---|",
    ]
    for a in checklist:
        linhas.append(f"| {a['prioridade']} | {a['acao']} | {a['status']} | {a['detalhe']} |")

    MARKDOWN_PATH.parent.mkdir(parents=True, exist_ok=True)
    MARKDOWN_PATH.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return MARKDOWN_PATH
