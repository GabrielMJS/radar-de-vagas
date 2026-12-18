"""Vagas direto das páginas das empresas (APIs públicas do Greenhouse, Lever e Ashby).

Vantagem sobre agregadores: o link já é o da candidatura original. Como esses quadros têm
vagas do mundo todo e de todas as áreas, só passam vagas de desenvolvimento, até pleno,
abertas a quem está no Brasil.
"""
import html
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

from collectors._comum import agora_iso, baixar, pausa_educada

CONFIG = Path(__file__).resolve().parent.parent / "config" / "empresas.yaml"

TITULO_DEV = re.compile(
    r"(?i)(developer|desenvolvedor|software engineer|engenheir[oa] de software|full[\s-]?stack|"
    r"back[\s-]?end|front[\s-]?end|python|react|node|data engineer|automation|automa[cç][aã]o)"
)
NIVEL_FORA = re.compile(
    r"(?i)\b(senior|s[eê]nior|sr|staff|principal|lead|head|manager|director|architect|intern|internship|est[aá]gi[oa])\b"
)
LOCAL_BR = re.compile(r"(?i)(bra[sz]il|bras[ií]lia|latam|latin america|s[aã]o paulo|rio de janeiro|anywhere|worldwide)")
SO_REMOTO = re.compile(r"(?i)^\s*(fully )?remot[eo]\s*$")


def interessa(titulo: str, local: str) -> bool:
    return bool(
        TITULO_DEV.search(titulo)
        and not NIVEL_FORA.search(titulo)
        and (LOCAL_BR.search(local) or SO_REMOTO.search(local))
    )


def _texto(bruto: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(bruto or ""))).strip()


def _vaga(titulo, empresa, local, descricao, url, fonte, publicada) -> dict:
    return {
        "titulo": titulo, "empresa": empresa, "localizacao": local, "descricao": descricao,
        "url": url, "fonte": fonte, "data_coleta": agora_iso(), "data_publicacao": publicada or "",
    }


def _greenhouse(slug: str) -> list[dict]:
    r = baixar(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", {"content": "true"})
    return [] if r is None else [
        _vaga(j["title"], slug, (j.get("location") or {}).get("name", ""), _texto(j.get("content")),
              j["absolute_url"], "Greenhouse", j.get("first_published") or j.get("updated_at"))
        for j in r.json().get("jobs", [])
    ]


def _lever(slug: str) -> list[dict]:
    r = baixar(f"https://api.lever.co/v0/postings/{slug}", {"mode": "json"})
    vagas = []
    for j in [] if r is None else r.json():
        local = (j.get("categories") or {}).get("location", "")
        if j.get("workplaceType") == "remote":
            local = f"{local} (remote)"
        criada = j.get("createdAt")
        publicada = datetime.fromtimestamp(criada / 1000, timezone.utc).isoformat() if criada else ""
        vagas.append(_vaga(j["text"], slug, local, j.get("descriptionPlain", ""), j["hostedUrl"], "Lever", publicada))
    return vagas


def _ashby(slug: str) -> list[dict]:
    r = baixar(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
    vagas = []
    for j in [] if r is None else r.json().get("jobs", []):
        local = j.get("location", "")
        if j.get("isRemote"):
            local = f"{local} (remote)"
        vagas.append(_vaga(j["title"], slug, local, j.get("descriptionPlain", ""), j["jobUrl"], "Ashby",
                           j.get("publishedAt")))
    return vagas


def coletar() -> list[dict]:
    leitores = {"greenhouse": _greenhouse, "lever": _lever, "ashby": _ashby}
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    vagas = []
    for plataforma, empresas in config.items():
        for slug in empresas:
            try:
                vagas.extend(v for v in leitores[plataforma](slug) if interessa(v["titulo"], v["localizacao"]))
            except (ValueError, KeyError, TypeError) as erro:
                print(f"[ats] {plataforma}/{slug}: resposta inesperada ({erro})")
            pausa_educada()
    return vagas
