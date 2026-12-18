from datetime import datetime, timezone
from pathlib import Path

import feedparser
import yaml

FEEDS_CONFIG_PATH = Path(__file__).parent.parent / "config" / "feeds.yaml"


def _carregar_feeds(caminho: Path = FEEDS_CONFIG_PATH) -> list[dict]:
    with open(caminho, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    return config.get("feeds", [])


def _separar_empresa_titulo(titulo_bruto: str) -> tuple[str, str]:
    # Feeds como We Work Remotely usam o formato "Empresa: Cargo".
    if ":" in titulo_bruto:
        empresa, _, titulo = titulo_bruto.partition(":")
        return empresa.strip(), titulo.strip()
    return "", titulo_bruto.strip()


def coletar() -> list[dict]:
    vagas = []
    agora = datetime.now(timezone.utc).isoformat()

    for feed_cfg in _carregar_feeds():
        url = feed_cfg["url"]
        fonte = feed_cfg.get("fonte", url)

        parsed = feedparser.parse(url)
        for entry in parsed.entries:
            titulo_bruto = entry.get("title", "")
            empresa, titulo = _separar_empresa_titulo(titulo_bruto)

            vagas.append(
                {
                    "titulo": titulo,
                    "empresa": empresa or fonte,
                    "localizacao": "remoto",
                    "descricao": entry.get("summary", "") or entry.get("description", ""),
                    "url": entry.get("link", ""),
                    "fonte": fonte,
                    "data_coleta": agora,
                }
            )

    return vagas
