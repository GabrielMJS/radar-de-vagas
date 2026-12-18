"""
Planilha de acompanhamento das candidaturas (por padrão, output/candidaturas.xlsx).

A aba de candidaturas é só incrementada (append): nada que você editar à mão (Status,
Observações) é sobrescrito pela rotina.
"""

import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from rotina.caminhos import RAIZ
from storage.db import normalizar_texto

load_dotenv()

# Mude com a variável RADAR_PLANILHA (ex.: para salvar na Área de Trabalho).
XLSX_PATH = Path(os.getenv("RADAR_PLANILHA") or RAIZ / "output" / "candidaturas.xlsx")

ABA_CANDIDATURAS = "Candidaturas"
ABA_MELHORIAS = "Melhorias do Currículo"
ABA_EXECUCOES = "Execuções"

CABECALHO_CANDIDATURAS = [
    "Data", "Empresa", "Cargo", "Link da Vaga", "Plataforma", "Score",
    "Currículo Utilizado", "Status", "Observações", "Carta de Apresentação",
]
COLUNA_LINK = 4
LARGURAS_CANDIDATURAS = [17, 28, 45, 50, 14, 7, 38, 20, 55, 80]
CABECALHO_EXECUCOES = [
    "Data", "Turno", "Foco", "Vagas coletadas", "Vagas novas analisadas",
    "Prontas para envio", "Revisar manualmente", "Meta de seleção",
]


def chave_link(url: str) -> str:
    return normalizar_texto(url).replace(" ", "")


def _linha_candidatura(vaga: dict) -> list:
    return [
        datetime.now().strftime("%d/%m/%Y %H:%M"),
        vaga.get("empresa", ""),
        vaga.get("titulo", ""),
        vaga.get("url", ""),
        vaga.get("fonte", ""),
        vaga.get("score", 0),
        Path(vaga.get("curriculo") or "").name,
        vaga.get("status", ""),
        vaga.get("observacoes", ""),
        vaga.get("carta", ""),
    ]


def _linhas_melhorias(lacunas: list[dict], total_vagas: int, checklist: list[dict]) -> list[list]:
    linhas = [
        [f"O QUE MELHORAR NO CURRÍCULO — atualizado em {datetime.now():%d/%m/%Y %H:%M}"],
        [f"Base: {total_vagas} vagas do seu alvo nos últimos 30 dias"],
        [],
        ["LACUNAS E HABILIDADES PEDIDAS PELAS VAGAS"],
        ["Habilidade", "% das vagas", "Nº de vagas", "Você tem?", "Como fechar a lacuna"],
    ]
    for l in lacunas:
        linhas.append([l["habilidade"], f"{l['frequencia']:.0%}", l["vagas"], l["no_perfil"], l["sugestao"]])
    linhas += [[], ["CHECKLIST DE AÇÕES (edite o status em profile/melhorias_curriculo.yaml)"],
               ["Prioridade", "Ação", "Status", "Detalhe"]]
    for a in checklist:
        linhas.append([a["prioridade"], a["acao"], a["status"], a["detalhe"]])
    return linhas


def _linha_execucao(resumo: dict) -> list:
    return [
        resumo["data"], resumo["turno"], resumo["foco"], resumo["coletadas"], resumo["analisadas"],
        resumo["prontas"], resumo["revisar"], f"{resumo['prontas']}/{resumo['meta_selecionar']}",
    ]


class PlanilhaExcel:
    def __init__(self, caminho: Path = XLSX_PATH):
        self.caminho = caminho
        self.url = str(caminho)
        self.descricao = caminho.name
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self.wb = load_workbook(caminho) if caminho.exists() else Workbook()
        if "Sheet" in self.wb.sheetnames and len(self.wb.sheetnames) == 1:
            self.wb["Sheet"].title = ABA_CANDIDATURAS

    def _aba(self, titulo: str, cabecalho: list[str] | None, larguras: list[int] | None = None):
        if titulo in self.wb.sheetnames:
            return self.wb[titulo]
        aba = self.wb.create_sheet(titulo)
        if cabecalho:
            aba.append(cabecalho)
            for col in range(1, len(cabecalho) + 1):
                aba.cell(row=1, column=col).font = Font(bold=True)
            aba.freeze_panes = "A2"
        for col, largura in enumerate(larguras or [], start=1):
            aba.column_dimensions[get_column_letter(col)].width = largura
        return aba

    def _candidaturas(self):
        aba = self.wb[ABA_CANDIDATURAS] if ABA_CANDIDATURAS in self.wb.sheetnames else None
        if aba is None or aba.max_row == 1 and aba.cell(1, 1).value is None:
            if aba is not None:
                self.wb.remove(aba)
            aba = self._aba(ABA_CANDIDATURAS, CABECALHO_CANDIDATURAS, LARGURAS_CANDIDATURAS)
            self.wb.move_sheet(aba, offset=-len(self.wb.sheetnames) + 1)
        return aba

    def links_registrados(self) -> set[str]:
        aba = self._candidaturas()
        return {
            chave_link(str(linha[COLUNA_LINK - 1]))
            for linha in aba.iter_rows(min_row=2, values_only=True)
            if linha[COLUNA_LINK - 1]
        }

    def registrar_candidaturas(self, vagas: list[dict]) -> None:
        aba = self._candidaturas()
        for vaga in vagas:
            aba.append(_linha_candidatura(vaga))

    def atualizar_melhorias(self, lacunas: list[dict], total_vagas: int, checklist: list[dict]) -> None:
        if ABA_MELHORIAS in self.wb.sheetnames:
            self.wb.remove(self.wb[ABA_MELHORIAS])
        aba = self._aba(ABA_MELHORIAS, None, [28, 40, 12, 26, 90])
        for linha in _linhas_melhorias(lacunas, total_vagas, checklist):
            aba.append(linha)

    def registrar_execucao(self, resumo: dict) -> None:
        self._aba(ABA_EXECUCOES, CABECALHO_EXECUCOES, [17, 8, 30, 16, 22, 18, 20, 16]).append(_linha_execucao(resumo))

    def salvar(self) -> None:
        self.wb.save(self.caminho)


def abrir_planilha() -> PlanilhaExcel:
    return PlanilhaExcel()
