"""Da vaga coletada até a planilha, sem rede e em pasta temporária."""
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

import main
from matching.scoring import carregar_perfil
from rotina.caminhos import RAIZ
from rotina.candidatura import CATEGORIA_DESENVOLVIMENTO, STATUS_DESCARTADA, STATUS_PRONTA, gerar_carta
from rotina.planilha import ABA_CANDIDATURAS, PlanilhaExcel, chave_link
from scripts.marcar import marcar_na_planilha
from storage.db import conectar, listar_pendentes_planilha

PERFIL = carregar_perfil(RAIZ / "profile" / "perfil.exemplo.yaml")
CONFIG = main.carregar_config()


def vaga(numero=1, **campos):
    return {
        "titulo": "Desenvolvedor Python Pleno", "empresa": "Acme", "localizacao": "Remoto",
        "descricao": "Experiência com Python, FastAPI, PostgreSQL e Docker.",
        "url": f"https://acme.example/{numero}", "fonte": "Teste", "data_coleta": "2026-01-01T00:00:00+00:00", **campos,
    }


class Carta(unittest.TestCase):
    def test_cita_so_techs_que_a_vaga_pede_e_o_perfil_tem(self):
        carta = gerar_carta(vaga(descricao="Python, Docker e Kotlin"), CATEGORIA_DESENVOLVIMENTO, PERFIL)
        self.assertIn("experiência prática com Python e Docker.", carta)
        self.assertNotIn("Kotlin", carta)
        self.assertIn("recrutamento da Acme", carta)

    def test_empresa_confidencial_e_vaga_sem_techs(self):
        carta = gerar_carta({"titulo": "Dev", "empresa": "Confidencial"}, CATEGORIA_DESENVOLVIMENTO, PERFIL)
        self.assertNotIn("Confidencial", carta)
        self.assertNotIn("experiência prática com", carta)


class Fluxo(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.db = self.pasta / "vagas.db"
        conexao = patch("main.conectar", lambda: conectar(self.db))
        conexao.start()
        self.addCleanup(conexao.stop)

    def processar(self, *vagas):
        return main.processar(list(vagas), PERFIL, CONFIG, "diario")

    def test_prepara_descarta_e_nao_repete(self):
        java = vaga(2, descricao="Python, FastAPI, Docker.\nExperiência sólida com Java obrigatória.")
        analisadas, com_status = self.processar(vaga(1), java)
        self.assertEqual(analisadas, 2)
        self.assertEqual([v["status"] for v in com_status], [STATUS_PRONTA, STATUS_DESCARTADA])
        self.assertEqual(self.processar(vaga(1)), (0, []))

    def test_planilha_recebe_so_o_que_nao_foi_descartado_e_aceita_mudanca_de_status(self):
        self.processar(vaga(1), vaga(2, descricao="Python, FastAPI, Docker.\nExperiência sólida com Java obrigatória."))
        with closing(conectar(self.db)) as conn:
            pendentes = listar_pendentes_planilha(conn)
        caminho = self.pasta / "candidaturas.xlsx"
        planilha = PlanilhaExcel(caminho)
        planilha.registrar_candidaturas(pendentes)
        planilha.salvar()
        self.assertEqual(PlanilhaExcel(caminho).links_registrados(), {chave_link("https://acme.example/1")})

        self.assertEqual(marcar_na_planilha(caminho, "https://acme.example/1", "Enviada"), 1)
        self.assertEqual(load_workbook(caminho)[ABA_CANDIDATURAS].cell(2, 8).value, "Enviada")

    def test_busca_descricao_quando_a_vaga_chega_sem_ela(self):
        texto = "Python, FastAPI, PostgreSQL e Docker. " * 10
        with patch("main.buscar_descricao", return_value=texto) as buscar:
            _, com_status = self.processar(vaga(1, descricao=""))
        buscar.assert_called_once()
        self.assertEqual(com_status[0]["status"], STATUS_PRONTA)

    def test_fonte_com_erro_nao_derruba_a_rotina(self):
        with patch("main._plano_de_coleta", return_value={"ok": (lambda: [vaga()], 5), "ruim": (lambda: 1 / 0, 5)}):
            vagas, falhas = main.coletar({"fontes": ["ruim", "ok"]}, CONFIG)
        self.assertEqual((len(vagas), falhas), (1, ["ruim"]))


if __name__ == "__main__":
    unittest.main()
