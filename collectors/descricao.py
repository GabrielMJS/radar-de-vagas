"""Busca a descrição completa de uma vaga pelo link, para vagas que chegaram sem ela.

Lê o JSON-LD "JobPosting", formato que sites de vagas publicam para os buscadores. Se o site
responder 429 (pedidos demais), espera e tenta de novo.
"""
import json
import re
import time

import requests
from bs4 import BeautifulSoup

from collectors._comum import HEADERS, TIMEOUT

ESPERAS_429 = (20, 45)  # segundos de espera a cada bloqueio antes de desistir da vaga


def _get(url: str) -> requests.Response | None:
    for espera in (*ESPERAS_429, None):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        except requests.RequestException:
            return None
        if resp.status_code == 429 and espera is not None:
            time.sleep(espera)
            continue
        return resp if resp.ok else None
    return None


def _texto_html(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for br in soup.find_all(["br", "li", "p", "h1", "h2", "h3", "h4"]):
        br.insert_before("\n")
    texto = soup.get_text(" ")
    texto = re.sub(r"[ \t\xa0]+", " ", texto)
    return re.sub(r"\n\s*\n+", "\n", texto).strip()


def extrair_json_ld(html: str) -> str:
    """Descrição do bloco JSON-LD "JobPosting" da página, ou "" se não houver."""
    soup = BeautifulSoup(html, "html.parser")
    for bloco in soup.find_all("script", type="application/ld+json"):
        try:
            dados = json.loads(bloco.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        itens = dados if isinstance(dados, list) else dados.get("@graph", [dados]) if isinstance(dados, dict) else []
        for item in itens:
            if isinstance(item, dict) and item.get("@type") == "JobPosting" and item.get("description"):
                return _texto_html(item["description"])
    return ""


def buscar_descricao(url: str) -> str:
    """Descrição completa da vaga em texto, ou "" se não deu para obter."""
    resp = _get(url) if url else None
    return extrair_json_ld(resp.text) if resp is not None else ""
