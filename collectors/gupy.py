from datetime import datetime, timezone

import requests

from collectors._comum import Parada

# API pública usada pelo buscador do portal gupy.io (não é scraping de HTML).
# Em nov/2026 o endpoint antigo (employability-portal.gupy.io/api/v1/jobs) passou a dar 404;
# o portal agora consulta este, com os mesmos parâmetros e o mesmo formato de resposta.
API_URL = "https://portal.gupy.io/api/job-search/jobs"
HEADERS = {"User-Agent": "Mozilla/5.0"}
LIMIT_POR_BUSCA = 50
MAX_PAGINAS = 4  # teto; na prática a parada antecipada encerra antes ao chegar nas vagas já vistas
TIMEOUT = 15
# Uma busca nacional devolve sobretudo vagas presenciais longe do candidato; buscar direto por
# remoto e pelo estado dele traz só o que pode ser aproveitado.
FILTRO_REMOTO = {"workplaceType": "remote"}


def _montar_vaga(job: dict, fonte: str) -> dict:
    cidade = job.get("city") or ""
    estado = job.get("state") or ""
    workplace = job.get("workplaceType") or ""
    if job.get("isRemoteWork") and not workplace:
        workplace = "remote"
    localizacao_partes = [p for p in [cidade, estado] if p]
    localizacao = ", ".join(localizacao_partes) if localizacao_partes else workplace
    if workplace and workplace.lower() not in localizacao.lower():
        localizacao = f"{localizacao} ({workplace})" if localizacao else workplace

    return {
        "titulo": job.get("name", ""),
        "empresa": job.get("careerPageName") or job.get("companyName") or "",
        "localizacao": localizacao,
        "descricao": job.get("description", "") or "",
        "url": job.get("jobUrl") or job.get("careerPageUrl") or "",
        "fonte": fonte,
        "data_coleta": datetime.now(timezone.utc).isoformat(),
        "data_publicacao": job.get("publishedDate") or "",
    }


def _buscar_termo(termo: str, filtro: dict) -> list[dict]:
    # Mais recentes primeiro: sem isso vinham vagas de 2022-2024 que o filtro de data descarta.
    # Pagina até MAX_PAGINAS, mas para assim que a lista chega nas vagas já vistas/antigas.
    parada = Parada(f"gupy '{termo}'")
    vagas = []
    for pagina in range(MAX_PAGINAS):
        params = {
            "jobName": termo, "offset": pagina * LIMIT_POR_BUSCA, "limit": LIMIT_POR_BUSCA,
            "sortBy": "publishedDate", "sortOrder": "desc", **filtro,
        }
        try:
            resp = requests.get(API_URL, params=params, headers=HEADERS, timeout=TIMEOUT)
            resp.raise_for_status()
        except requests.RequestException as e:
            # Sem isso, uma API fora do ar parecia apenas "0 vagas" no log por semanas.
            print(f"[gupy] erro na busca '{termo}' {filtro}: {e}")
            break

        dados = resp.json()
        jobs = dados.get("data", []) if isinstance(dados, dict) else []
        for job in jobs:
            vaga = _montar_vaga(job, "Gupy")
            if parada.ver(vaga):
                return vagas
            vagas.append(vaga)
        if len(jobs) < LIMIT_POR_BUSCA:
            break  # última página
    return vagas


def coletar(termos_busca: list[str] | None = None, estado: str | None = None) -> list[dict]:
    """`estado` é o nome por extenso (ex.: "São Paulo"); sem ele, busca só vagas remotas."""
    filtros = [FILTRO_REMOTO] + ([{"state": estado}] if estado else [])
    if termos_busca is None:
        termos_busca = [
            "Software Engineer",
            "Desenvolvedor Backend Python",
            "Full Stack Developer",
            "Analista de Sistemas",
        ]

    vagas = []
    vistos_nesta_coleta = set()
    for termo in termos_busca:
        for filtro in filtros:
            for vaga in _buscar_termo(termo, filtro):
                chave = (vaga["titulo"], vaga["empresa"], vaga["url"])
                if chave in vistos_nesta_coleta:
                    continue
                vistos_nesta_coleta.add(chave)
                vagas.append(vaga)

    return vagas
