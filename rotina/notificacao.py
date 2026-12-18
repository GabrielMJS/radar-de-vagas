"""Aviso no Windows ao final do turno, quando há vagas novas para se candidatar."""

import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "scripts" / "notificar.ps1"


def notificar_windows(titulo: str, texto: str, arquivo: Path | None = None) -> None:
    if sys.platform != "win32":
        return
    ambiente = {**os.environ, "TOAST_TITULO": titulo, "TOAST_TEXTO": texto, "TOAST_ARQUIVO": str(arquivo or "")}
    try:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT)],
            env=ambiente,
            capture_output=True,
            timeout=30,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as erro:
        # A notificação é conveniência: se falhar, a rotina segue e o relatório continua salvo.
        print(f"[aviso] não foi possível mostrar a notificação do Windows: {erro}")


def avisar_resultado_turno(prontas: list[dict], revisar: list[dict], caminho_planilha: Path) -> None:
    if not prontas and not revisar:
        return
    titulo = f"{len(prontas)} vaga(s) pronta(s) para você se candidatar"
    if revisar:
        titulo += f" + {len(revisar)} para revisar"
    if prontas:
        melhor = max(prontas, key=lambda v: v.get("score", 0))
        empresa = melhor.get("empresa") or "empresa não informada"
        texto = f"Melhor: {melhor['titulo']} — {empresa} (score {melhor['score']})."
    else:
        texto = "Confira as vagas marcadas como 'Revisar manualmente' na planilha."
    notificar_windows(titulo, texto, caminho_planilha)
