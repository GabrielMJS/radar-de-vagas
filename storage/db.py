import hashlib
import re
import sqlite3
import unicodedata
from pathlib import Path

DB_PATH = Path(__file__).parent / "vagas.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS vagas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hash_dedup TEXT UNIQUE NOT NULL,
    titulo TEXT NOT NULL,
    empresa TEXT NOT NULL,
    localizacao TEXT,
    descricao TEXT,
    url TEXT,
    fonte TEXT NOT NULL,
    data_coleta TEXT NOT NULL,
    score INTEGER NOT NULL
);
"""

# Colunas adicionadas depois da primeira versão; conectar() as cria em bancos antigos.
COLUNAS_CANDIDATURA = {
    "data_publicacao": "TEXT",
    "modalidade": "TEXT",
    "status": "TEXT",
    "curriculo": "TEXT",
    "carta": "TEXT",
    "observacoes": "TEXT",
    "turno": "TEXT",
    "registrada_planilha": "INTEGER NOT NULL DEFAULT 0",
}


def normalizar_texto(texto: str) -> str:
    if not texto:
        return ""
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    texto = texto.lower().strip()
    texto = re.sub(r"[^a-z0-9]+", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def gerar_hash_dedup(vaga: dict) -> str:
    url = (vaga.get("url") or "").strip()
    if url:
        chave = normalizar_texto(url).replace(" ", "")
    else:
        chave = "|".join(
            [
                normalizar_texto(vaga.get("empresa", "")),
                normalizar_texto(vaga.get("titulo", "")),
                normalizar_texto(vaga.get("localizacao", "")),
            ]
        )
    return hashlib.sha256(chave.encode("utf-8")).hexdigest()


def conectar(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    existentes = {linha["name"] for linha in conn.execute("PRAGMA table_info(vagas)")}
    for coluna, tipo in COLUNAS_CANDIDATURA.items():
        if coluna not in existentes:
            conn.execute(f"ALTER TABLE vagas ADD COLUMN {coluna} {tipo}")
    conn.commit()
    return conn


def vaga_ja_existe(conn: sqlite3.Connection, hash_dedup: str) -> bool:
    cur = conn.execute("SELECT 1 FROM vagas WHERE hash_dedup = ?", (hash_dedup,))
    return cur.fetchone() is not None


def salvar_vaga(conn: sqlite3.Connection, vaga: dict, score: int) -> int | None:
    """Grava a vaga e devolve o id, ou None se ela já estava no histórico."""
    hash_dedup = gerar_hash_dedup(vaga)
    if vaga_ja_existe(conn, hash_dedup):
        return None
    cur = conn.execute(
        """
        INSERT INTO vagas (hash_dedup, titulo, empresa, localizacao, descricao, url, fonte, data_coleta,
                           score, data_publicacao, modalidade, status, curriculo, carta, observacoes, turno)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            hash_dedup,
            vaga.get("titulo", ""),
            vaga.get("empresa", ""),
            vaga.get("localizacao", ""),
            vaga.get("descricao", ""),
            vaga.get("url", ""),
            vaga.get("fonte", ""),
            vaga.get("data_coleta", ""),
            score,
            vaga.get("data_publicacao", ""),
            vaga.get("modalidade", ""),
            vaga.get("status", ""),
            vaga.get("curriculo", ""),
            vaga.get("carta", ""),
            vaga.get("observacoes", ""),
            vaga.get("turno", ""),
        ),
    )
    conn.commit()
    return cur.lastrowid


def listar_vagas_ranqueadas(conn: sqlite3.Connection, score_minimo: int = 0) -> list[dict]:
    cur = conn.execute(
        """
        SELECT * FROM vagas
        WHERE score >= ?
        ORDER BY score DESC, data_coleta DESC
        """,
        (score_minimo,),
    )
    return [dict(linha) for linha in cur.fetchall()]


def listar_pendentes_planilha(conn: sqlite3.Connection) -> list[dict]:
    """Vagas com status de candidatura que ainda não foram enviadas para a planilha."""
    cur = conn.execute(
        """
        SELECT * FROM vagas
        WHERE registrada_planilha = 0 AND COALESCE(status, '') NOT IN ('', 'Descartada')
        ORDER BY score DESC
        """
    )
    return [dict(linha) for linha in cur.fetchall()]


def marcar_registradas_planilha(conn: sqlite3.Connection, ids: list[int]) -> None:
    conn.executemany("UPDATE vagas SET registrada_planilha = 1 WHERE id = ?", [(i,) for i in ids])
    conn.commit()


def listar_vagas_recentes(conn: sqlite3.Connection, desde_iso: str) -> list[dict]:
    cur = conn.execute("SELECT * FROM vagas WHERE data_coleta >= ?", (desde_iso,))
    return [dict(linha) for linha in cur.fetchall()]
