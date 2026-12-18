import os
from datetime import datetime, timezone

import requests

API_URL = "https://serpapi.com/search.json"
TIMEOUT = 20


def _montar_vaga(job: dict) -> dict:
    apply_options = job.get("apply_options") or []
    url = apply_options[0]["link"] if apply_options else job.get("share_link", "")

    return {
        "titulo": job.get("title", ""),
        "empresa": job.get("company_name", ""),
        "localizacao": job.get("location", ""),
        "descricao": job.get("description", "") or "",
        "url": url,
        "fonte": "Google Jobs",
        "data_coleta": datetime.now(timezone.utc).isoformat(),
    }


def _buscar_termo(termo: str, localizacao: str, api_key: str) -> list[dict]:
    params = {
        "engine": "google_jobs",
        "q": termo,
        "location": localizacao,
        "google_domain": "google.com.br",
        "hl": "pt-br",
        "gl": "br",
        "api_key": api_key,
    }
    try:
        resp = requests.get(API_URL, params=params, timeout=TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException:
        return []

    dados = resp.json()
    jobs = dados.get("jobs_results", [])
    return [_montar_vaga(job) for job in jobs]


def coletar(termos_busca: list[str] | None = None, localizacao: str = "Brazil") -> list[dict]:
    """
    Usa a API do SerpApi (https://serpapi.com/google-jobs-api) para consultar o agregador
    Google Jobs, em vez de fazer scraping direto do Google Search — o Google bloqueia
    automação de forma muito mais agressiva que outros sites de vagas.

    Exige SERPAPI_API_KEY no .env. O free tier da SerpApi cobre ~100 buscas/mês; cada
    termo em termos_busca consome uma busca por execução, então monitore o volume se
    rodar o coletor com frequência.
    """
    api_key = os.getenv("SERPAPI_API_KEY")
    if not api_key:
        raise RuntimeError("SERPAPI_API_KEY precisa estar definida no .env para o coletor do Google Jobs.")

    if termos_busca is None:
        termos_busca = [
            "Software Engineer",
            "Desenvolvedor Backend Python",
            "Full Stack Developer",
        ]

    vagas = []
    for termo in termos_busca:
        vagas.extend(_buscar_termo(termo, localizacao, api_key))

    return vagas
