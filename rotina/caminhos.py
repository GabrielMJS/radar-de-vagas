"""Caminhos do projeto e escolha entre o arquivo pessoal e o de exemplo."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def arquivo_pessoal(nome: str) -> Path:
    """`profile/<nome>.yaml` (fora do Git) se existir; senão, a versão `.exemplo.yaml`."""
    pessoal = RAIZ / "profile" / f"{nome}.yaml"
    return pessoal if pessoal.exists() else RAIZ / "profile" / f"{nome}.exemplo.yaml"
