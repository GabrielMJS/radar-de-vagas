"""Utilitários compartilhados pelos coletores baseados em HTML/JSON públicos."""

import random
import time
import unicodedata
from datetime import datetime, timezone

import requests

USER_AGENT = "Mozilla/5.0 (compatible; radar-de-vagas/1.0)"
HEADERS = {"User-Agent": USER_AGENT, "Accept-Language": "pt-BR,pt;q=0.9"}
TIMEOUT = 20


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def baixar(url: str, params: dict | None = None) -> requests.Response | None:
    try:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        return resp
    except requests.RequestException:
        return None


def pausa_educada() -> None:
    # Intervalo entre requisições ao mesmo site para não gerar tráfego agressivo.
    time.sleep(random.uniform(1.0, 2.5))


# --- Parada antecipada -------------------------------------------------------------------
# As buscas são feitas ordenadas da vaga mais nova para a mais antiga. Quando aparecem
# SEGUIDAS_PARA_PARAR vagas "antigas" em sequência (já vistas no banco/planilha ou publicadas
# antes do limite de dias), o resto da lista também é antigo: a busca para e o coletor passa
# para o próximo termo/plataforma. Mais de 1 seguida porque as listas costumam abrir com
# vagas patrocinadas/fixadas fora da ordem de data.
SEGUIDAS_PARA_PARAR = 3
_conhecidas: set[str] = set()
_limite_horas: float | None = None
_chave_fn = lambda url: url  # noqa: E731 - substituída por configurar_parada()
buscas_interrompidas = 0  # quantas buscas pararam cedo nesta execução (exibido no log)


def configurar_parada(conhecidas: set[str], limite_horas: float | None, chave_fn) -> None:
    """Chamado pelo main.py antes da coleta. `conhecidas` já vem normalizado por `chave_fn`."""
    global _conhecidas, _limite_horas, _chave_fn, buscas_interrompidas
    _conhecidas, _limite_horas, _chave_fn = set(conhecidas), limite_horas, chave_fn
    buscas_interrompidas = 0


def _horas_desde(data_iso: str) -> float | None:
    if not data_iso:
        return None
    try:
        data = datetime.fromisoformat(data_iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    if data.tzinfo is None:
        data = data.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - data).total_seconds() / 3600


def vaga_antiga(vaga: dict) -> bool:
    if _chave_fn(vaga.get("url") or "") in _conhecidas:
        return True
    horas = _horas_desde(vaga.get("data_publicacao") or "")
    return horas is not None and _limite_horas is not None and horas > _limite_horas


class Parada:
    """Conta vagas antigas seguidas numa busca; `ver()` devolve True quando é hora de parar."""

    def __init__(self, nome: str):
        self.nome, self.seguidas, self.parou = nome, 0, False

    def ver(self, vaga: dict) -> bool:
        self.seguidas = self.seguidas + 1 if vaga_antiga(vaga) else 0
        if self.seguidas >= SEGUIDAS_PARA_PARAR and not self.parou:
            global buscas_interrompidas
            buscas_interrompidas += 1
            self.parou = True
        return self.parou


def slug(termo: str) -> str:
    texto = unicodedata.normalize("NFKD", termo).encode("ascii", "ignore").decode("ascii")
    return "-".join(texto.lower().split())
