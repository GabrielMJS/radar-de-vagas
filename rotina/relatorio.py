from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).parent.parent
RELATORIOS_DIR = RAIZ / "output" / "relatorios"


def gerar_relatorio(resumo: dict, selecionadas: list[dict], lacunas: list[dict], url_planilha: str) -> str:
    agora = datetime.now()
    top = sorted(selecionadas, key=lambda v: v.get("score", 0), reverse=True)[:5]
    linhas = [
        f"Assunto: Relatório de Oportunidades - {agora:%d/%m/%Y} {agora:%H:%M}",
        "",
        f"Turno: {resumo['turno']} ({resumo['foco']})",
        f"- Vagas coletadas nas plataformas: {resumo['coletadas']}",
        f"- Vagas novas analisadas: {resumo['analisadas']} (meta: {resumo['meta_analisar']})",
        f"- Candidaturas preparadas: {resumo['prontas']} (meta: {resumo['meta_selecionar']})",
        f"- Ações pendentes / Requer atenção manual: {resumo['revisar']}",
        "- Top 5 Oportunidades (Score + Link):",
    ]
    if top:
        for i, v in enumerate(top, start=1):
            empresa = v.get("empresa") or "Empresa não informada"
            linhas.append(f"  {i}. {v['titulo']} - {empresa} (Score: {v['score']}) - {v['url']}")
    else:
        linhas.append("  (nenhuma vaga nova acima do score mínimo neste turno)")

    if lacunas:
        linhas += ["", "- Melhorias no currículo (habilidades mais pedidas que faltam):"]
        for l in lacunas[:3]:
            linhas.append(f"  • {l['habilidade']}: {l['frequencia']:.0%} das vagas — {l['sugestao']}")

    if resumo.get("falhas"):
        linhas += ["", f"- Fontes com falha neste turno: {', '.join(resumo['falhas'])}"]

    linhas += ["", f"- Link da Planilha de Controle: {url_planilha}"]
    return "\n".join(linhas)


def salvar_relatorio(texto: str) -> Path:
    RELATORIOS_DIR.mkdir(parents=True, exist_ok=True)
    caminho = RELATORIOS_DIR / f"relatorio_{datetime.now():%Y-%m-%d_%H%M}.txt"
    caminho.write_text(texto + "\n", encoding="utf-8")
    return caminho
