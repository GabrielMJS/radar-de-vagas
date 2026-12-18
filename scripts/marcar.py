"""Atualiza o status de uma vaga no banco e na planilha.

Uso: python scripts/marcar.py <id_vaga> <Status> [observação]
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from openpyxl import load_workbook  # noqa: E402

from candidatar import planilha_aberta_no_excel  # noqa: E402
from rotina.planilha import ABA_CANDIDATURAS, XLSX_PATH  # noqa: E402
from storage.db import conectar  # noqa: E402


def marcar_na_planilha(caminho: Path, url: str, status: str, obs: str = "") -> int:
    """Atualiza as linhas com o link da vaga e devolve quantas foram alteradas."""
    wb = load_workbook(caminho)
    aba = wb[ABA_CANDIDATURAS]
    col = {celula.value: celula.column for celula in aba[1]}
    marca = f"{status} em {datetime.now():%d/%m/%Y %H:%M}" + (f" — {obs}" if obs else "")
    alteradas = 0
    for linha in range(2, aba.max_row + 1):
        if aba.cell(linha, col["Link da Vaga"]).value == url:
            aba.cell(linha, col["Status"]).value = status
            celula = aba.cell(linha, col["Observações"])
            celula.value = f"{celula.value} | {marca}" if celula.value else marca
            alteradas += 1
    wb.save(caminho)
    return alteradas


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("id", type=int)
    parser.add_argument("status")
    parser.add_argument("obs", nargs="?", default="")
    args = parser.parse_args()

    conn = conectar()
    vaga = conn.execute("SELECT url, empresa, titulo FROM vagas WHERE id = ?", (args.id,)).fetchone()
    if vaga is None:
        sys.exit(f"vaga {args.id} não existe no banco")
    conn.execute("UPDATE vagas SET status = ? WHERE id = ?", (args.status, args.id))
    conn.commit()
    conn.close()
    if not XLSX_PATH.exists() or planilha_aberta_no_excel(XLSX_PATH):
        sys.exit("banco atualizado; a planilha não existe ou está aberta no Excel")
    linhas = marcar_na_planilha(XLSX_PATH, vaga["url"], args.status, args.obs)
    print(f"{vaga['empresa']} — {vaga['titulo']}: {args.status} ({linhas} linha(s) na planilha)")


if __name__ == "__main__":
    main()
