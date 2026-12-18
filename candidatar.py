"""
Modo candidatura: percorre as vagas "Pronta para envio" da planilha, abre-as em lotes numa
janela nova do seu navegador (uma aba por vaga, com as suas contas já logadas), copia a carta de
apresentação para a área de transferência e registra na planilha o que você fez.

O envio continua sendo seu: você lê a vaga, anexa o currículo e responde o formulário.

Uso:
    python candidatar.py             # vagas "Pronta para envio"
    python candidatar.py --revisar   # inclui também as "Revisar manualmente"
"""

import argparse
import os
import subprocess
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

import yaml
from openpyxl import load_workbook

from rotina.candidatura import STATUS_PRONTA, STATUS_REVISAR
from rotina.caminhos import RAIZ
from rotina.planilha import ABA_CANDIDATURAS, XLSX_PATH
from storage.db import conectar

STATUS_ENVIADA = "Enviada"
STATUS_DESCARTADA = "Descartada"

MENU = (
    "[e] enviei  [d] descartar  [p] pular  [c] copiar carta  [r] copiar caminho do currículo  "
    "[a] abrir a vaga de novo  [q] sair"
)
# Vagas por janela: abrir dezenas de abas de uma vez deixa o navegador lento.
TAMANHO_LOTE = 10
NAVEGADORES_CHROMIUM = {"msedge", "chrome", "brave", "opera", "vivaldi"}


def copiar(texto: str) -> bool:
    # Set-Clipboard via variável de ambiente preserva acentos e quebras de linha sem
    # depender de aspas na linha de comando.
    try:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", "Set-Clipboard -Value $env:CLIP_TEXTO"],
            env={**os.environ, "CLIP_TEXTO": texto},
            capture_output=True,
            timeout=15,
            check=True,
        )
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def _chrome() -> Path | None:
    """Executável do Google Chrome, pelo registro "App Paths" (onde o instalador se registra)."""
    if sys.platform != "win32":
        return None
    import winreg

    for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(raiz, r"Software\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe") as reg:
                caminho, _ = winreg.QueryValueEx(reg, "")
        except OSError:
            continue
        if Path(caminho).exists():
            return Path(caminho)
    return None


def _navegador() -> Path | None:
    """Chrome se estiver instalado; senão, o navegador padrão do Windows."""
    return _chrome() or _navegador_padrao()


def _navegador_padrao() -> Path | None:
    """Executável do navegador padrão do Windows (lido do registro), ou None se não achar."""
    if sys.platform != "win32":
        return None
    try:
        import winreg

        chave_escolha = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chave_escolha) as reg:
            prog_id, _ = winreg.QueryValueEx(reg, "ProgId")
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"{prog_id}\shell\open\command") as reg:
            comando, _ = winreg.QueryValueEx(reg, "")
    except OSError:
        return None
    # O comando vem como: "C:\...\msedge.exe" --single-argument %1
    exe = comando.split('"')[1] if comando.startswith('"') else comando.split(" ")[0]
    return Path(exe) if Path(exe).exists() else None


def abrir_em_nova_janela(urls: list[str]) -> bool:
    """Abre as URLs como abas de uma janela nova, na ordem recebida. Devolve False se não deu."""
    exe = _navegador()
    if exe is None or not urls:
        return False
    nome = exe.stem.lower()
    try:
        if nome in NAVEGADORES_CHROMIUM:
            subprocess.Popen([str(exe), "--new-window", *urls])
        elif nome == "firefox":
            subprocess.Popen([str(exe), "-new-window", urls[0]])
            for url in urls[1:]:
                subprocess.Popen([str(exe), "-new-tab", url])
        else:
            return False
    except OSError:
        return False
    return True


def abrir_aba(url: str) -> None:
    """Abre uma vaga numa aba da janela atual do navegador escolhido (Chrome, se houver)."""
    exe = _navegador()
    try:
        if exe is not None:
            subprocess.Popen([str(exe), url])
            return
    except OSError:
        pass
    webbrowser.open(url)


def planilha_aberta_no_excel(caminho: Path) -> bool:
    try:
        with open(caminho, "r+b"):
            return False
    except PermissionError:
        return True


def atualizar_banco(url: str, status: str) -> None:
    conn = conectar()
    conn.execute("UPDATE vagas SET status = ? WHERE url = ?", (status, url))
    conn.commit()
    conn.close()


def _colunas(aba) -> dict[str, int]:
    return {celula.value: celula.column for celula in aba[1] if celula.value}


def _valor(aba, linha: int, colunas: dict[str, int], nome: str):
    return aba.cell(row=linha, column=colunas[nome]).value if nome in colunas else None


def _salvar(wb, caminho: Path) -> None:
    while True:
        try:
            wb.save(caminho)
            return
        except PermissionError:
            input("A planilha está aberta no Excel. Feche-a e aperte Enter para salvar...")


def _registrar(wb, aba, linha: int, colunas: dict[str, int], status: str, caminho: Path) -> None:
    aba.cell(row=linha, column=colunas["Status"]).value = status
    if "Observações" in colunas:
        celula = aba.cell(row=linha, column=colunas["Observações"])
        marca = f"{status} em {datetime.now():%d/%m/%Y %H:%M}"
        celula.value = f"{celula.value} | {marca}" if celula.value else marca
    _salvar(wb, caminho)
    atualizar_banco(_valor(aba, linha, colunas, "Link da Vaga") or "", status)


def _caminho_curriculo(nome_arquivo: str | None) -> Path | None:
    # Só PDF serve para anexar; linhas antigas (ou arquivos removidos) caem no currículo padrão.
    if nome_arquivo and nome_arquivo.lower().endswith(".pdf") and (RAIZ / "curriculo" / nome_arquivo).exists():
        return RAIZ / "curriculo" / nome_arquivo
    with open(RAIZ / "config" / "rotina.yaml", encoding="utf-8") as f:
        padrao = RAIZ / yaml.safe_load(f)["curriculos"]["padrao"]
    return padrao if padrao.exists() else None


def candidatar(caminho: Path = XLSX_PATH, incluir_revisar: bool = False) -> None:
    if not caminho.exists():
        print(f"Planilha não encontrada em {caminho}. Rode a rotina (python main.py) primeiro.")
        return
    if planilha_aberta_no_excel(caminho):
        print("A planilha está aberta no Excel. Feche-a antes de começar (o script precisa salvar nela).")
        return

    wb = load_workbook(caminho)
    aba = wb[ABA_CANDIDATURAS]
    colunas = _colunas(aba)
    alvos = {STATUS_PRONTA, STATUS_REVISAR} if incluir_revisar else {STATUS_PRONTA}
    fila = [
        linha for linha in range(2, aba.max_row + 1)
        if _valor(aba, linha, colunas, "Status") in alvos
    ]
    fila.sort(key=lambda linha: _valor(aba, linha, colunas, "Score") or 0, reverse=True)

    if not fila:
        print("Nenhuma vaga pendente. Quando a rotina encontrar novas, você recebe o aviso do Windows.")
        return

    print(f"\n{len(fila)} vaga(s) para você se candidatar, em janelas de até {TAMANHO_LOTE} abas.\n")
    resultado = {STATUS_ENVIADA: 0, STATUS_DESCARTADA: 0, "puladas": 0}

    for inicio in range(0, len(fila), TAMANHO_LOTE):
        lote = fila[inicio:inicio + TAMANHO_LOTE]
        urls = [_valor(aba, linha, colunas, "Link da Vaga") or "" for linha in lote]
        em_janela = abrir_em_nova_janela([u for u in urls if u])
        print("═" * 70)
        if em_janela:
            print(f"Abri {len(lote)} vaga(s) numa janela nova do navegador, na mesma ordem desta lista.")
        else:
            print("Não consegui abrir a janela nova; cada vaga vai abrir no navegador quando chegar a vez dela.")

        for aba_navegador, linha in enumerate(lote, start=1):
            posicao = inicio + aba_navegador
            url = _valor(aba, linha, colunas, "Link da Vaga") or ""
            carta = _valor(aba, linha, colunas, "Carta de Apresentação") or ""
            curriculo = _caminho_curriculo(_valor(aba, linha, colunas, "Currículo Utilizado"))

            print("─" * 70)
            print(f"[{posicao}/{len(fila)}] Score {_valor(aba, linha, colunas, 'Score')} · {_valor(aba, linha, colunas, 'Plataforma')}")
            print(f"{_valor(aba, linha, colunas, 'Cargo')} — {_valor(aba, linha, colunas, 'Empresa') or 'empresa não informada'}")
            if _valor(aba, linha, colunas, "Observações"):
                print(_valor(aba, linha, colunas, "Observações"))
            if _valor(aba, linha, colunas, "Status") == STATUS_REVISAR:
                print("⚠ Score perto do corte: leia os requisitos com atenção antes de enviar.")

            if not url:
                print("→ Vaga sem link na planilha.")
            elif em_janela:
                print(f"→ É a aba {aba_navegador} da janela nova.")
            else:
                abrir_aba(url)
                print("→ Vaga aberta no navegador.")
            if carta and copiar(carta):
                print("→ Carta de apresentação copiada (Ctrl+V para colar).")
            if curriculo:
                print(f"→ Currículo: {curriculo}")

            while True:
                escolha = input(f"{MENU}\n> ").strip().lower()
                if escolha == "e":
                    _registrar(wb, aba, linha, colunas, STATUS_ENVIADA, caminho)
                    resultado[STATUS_ENVIADA] += 1
                    print("✔ Marcada como Enviada.")
                    break
                if escolha == "d":
                    _registrar(wb, aba, linha, colunas, STATUS_DESCARTADA, caminho)
                    resultado[STATUS_DESCARTADA] += 1
                    print("✖ Marcada como Descartada.")
                    break
                if escolha == "p":
                    resultado["puladas"] += 1
                    print("↷ Pulada (continua pendente para a próxima vez).")
                    break
                if escolha == "c":
                    print("→ Carta copiada de novo." if carta and copiar(carta) else "Sem carta para copiar.")
                elif escolha == "r":
                    ok = curriculo and copiar(str(curriculo))
                    print("→ Caminho do currículo copiado: cole na janela de anexar arquivo." if ok else "Currículo não encontrado.")
                elif escolha == "a":
                    if url:
                        abrir_aba(url)
                        print("→ Vaga aberta de novo no navegador.")
                    else:
                        print("Vaga sem link na planilha.")
                elif escolha == "q":
                    _resumo(resultado, len(fila) - posicao + 1)
                    return
                else:
                    print("Opção inválida.")

    _resumo(resultado, 0)


def _resumo(resultado: dict, restantes: int) -> None:
    print("─" * 70)
    print(
        f"Enviadas: {resultado[STATUS_ENVIADA]} | Descartadas: {resultado[STATUS_DESCARTADA]} | "
        f"Puladas: {resultado['puladas']}" + (f" | Não vistas: {restantes}" if restantes else "")
    )
    print("Boa sorte! 🍀")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--revisar", action="store_true", help="inclui as vagas 'Revisar manualmente'")
    args = parser.parse_args()
    candidatar(incluir_revisar=args.revisar)


if __name__ == "__main__":
    main()
