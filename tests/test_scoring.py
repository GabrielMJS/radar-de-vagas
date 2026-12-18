import unittest

from matching.scoring import (
    MODALIDADE_FORA, MODALIDADE_INDEFINIDA, MODALIDADE_LOCAL_ACEITO, MODALIDADE_REMOTA,
    avaliar_modalidade, calcular_match, contem_termo, normalizar_titulo,
)
from storage.db import normalizar_texto

PERFIL = {
    "cargos_prioritarios": {"tier1": ["Desenvolvedor Backend"], "tier2": ["Analista de Sistemas"], "tier3": []},
    "stack": {"backend": ["Python", "FastAPI", "Git"]},
    "termos_nivel_desejado": ["pleno"],
    "termos_senioridade_excessiva": ["senior"],
    "modalidade": {"termos_remoto": ["remoto"], "locais_aceitos": ["São Paulo"], "locais_genericos": ["Brasil"]},
}


class Scoring(unittest.TestCase):
    def test_casa_por_palavra_inteira(self):
        self.assertTrue(contem_termo(normalizar_texto("Git e Docker"), "git"))
        self.assertFalse(contem_termo(normalizar_texto("marketing digital"), "git"))

    def test_titulo_neutro_em_genero(self):
        for titulo in ("Desenvolvedor(a) Backend", "Pessoa Desenvolvedora Backend"):
            self.assertEqual(normalizar_titulo(titulo), "desenvolvedor backend")

    def test_modalidade(self):
        casos = {"São Paulo, SP": MODALIDADE_LOCAL_ACEITO, "Recife (remoto)": MODALIDADE_REMOTA,
                 "Recife, PE": MODALIDADE_FORA, "Brasil": MODALIDADE_INDEFINIDA, "": MODALIDADE_INDEFINIDA}
        for local, esperado in casos.items():
            with self.subTest(local=local):
                self.assertEqual(avaliar_modalidade({"titulo": "Dev", "localizacao": local}, PERFIL), esperado)

    def test_soma_dos_criterios(self):
        vaga = {"titulo": "Desenvolvedor Backend Pleno", "descricao": "Python e FastAPI", "localizacao": "Remoto"}
        self.assertEqual(calcular_match(vaga, PERFIL), 30 + 2 * 6 + 15 + 10)

    def test_senioridade_derruba_e_score_fica_entre_0_e_100(self):
        vaga = {"titulo": "Desenvolvedor Backend Sênior", "descricao": "Python", "localizacao": "Recife, PE"}
        self.assertEqual(calcular_match(vaga, PERFIL), 0)


if __name__ == "__main__":
    unittest.main()
