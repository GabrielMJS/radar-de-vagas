import unittest
from unittest.mock import Mock, patch

from collectors import _comum, gupy
from collectors.ats import interessa
from collectors.descricao import extrair_json_ld


class Coletores(unittest.TestCase):
    def setUp(self):
        _comum.configurar_parada({"velha"}, None, lambda url: url)
        self.addCleanup(_comum.configurar_parada, set(), None, lambda url: url)

    def test_parada_exige_vagas_antigas_em_sequencia(self):
        parada = _comum.Parada("teste")
        sequencia = ["velha", "velha", "nova", "velha", "velha", "velha"]
        self.assertEqual([parada.ver({"url": u}) for u in sequencia], [False] * 5 + [True])

    def test_ats_filtra_area_nivel_e_local(self):
        self.assertTrue(interessa("Backend Developer", "Brazil"))
        self.assertTrue(interessa("Software Engineer", "Remote"))
        self.assertFalse(interessa("Senior Software Engineer", "Brazil"))
        self.assertFalse(interessa("Software Engineer", "Berlin"))
        self.assertFalse(interessa("Account Executive", "Brazil"))

    def test_gupy_busca_remoto_e_estado_sem_duplicar(self):
        resposta = Mock()
        resposta.json.return_value = {"data": [{
            "name": "Dev Python", "careerPageName": "Acme", "city": "Campinas", "state": "São Paulo",
            "workplaceType": "hybrid", "jobUrl": "https://acme.example/1",
        }]}
        with patch("collectors.gupy.requests.get", return_value=resposta) as get:
            vagas = gupy.coletar(["Python"], "São Paulo")
        self.assertEqual(get.call_count, 2)
        self.assertEqual(len(vagas), 1)
        self.assertEqual(vagas[0]["localizacao"], "Campinas, São Paulo (hybrid)")

    def test_json_ld(self):
        html = ('<script type="application/ld+json">{quebrado</script>'
                '<script type="application/ld+json">{"@graph": [{"@type": "JobPosting", '
                '"description": "<p>Python</p><p>Docker</p>"}]}</script>')
        self.assertEqual(extrair_json_ld(html).split(), ["Python", "Docker"])
        self.assertEqual(extrair_json_ld("<p>sem dados</p>"), "")


if __name__ == "__main__":
    unittest.main()
