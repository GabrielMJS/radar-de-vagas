import unittest

from matching.eliminatorios import motivo_eliminacao


PERFIL = {
    "linguagens": {"principal": "Python", "dominadas": ["TypeScript", "JavaScript", "Node.js", "React"]},
    "descartar_suporte": True,
}


def motivo(titulo="Desenvolvedor Pleno", descricao="", perfil=PERFIL):
    return motivo_eliminacao({"titulo": titulo, "descricao": descricao}, perfil)


class Eliminatorios(unittest.TestCase):
    def test_falta_de_informacao_nao_elimina(self):
        self.assertIsNone(motivo())
        self.assertIsNone(motivo_eliminacao({"titulo": "Desenvolvedor"}, PERFIL))

    def test_nivel(self):
        self.assertEqual(motivo("Desenvolvedor Sênior"), "nível acima de pleno")
        self.assertEqual(motivo("Estagiário de TI"), "estágio")
        self.assertIsNone(motivo("Desenvolvedor Pleno/Sênior"))
        self.assertIsNone(motivo("Trainee de Tecnologia"))

    def test_suporte_head_e_aprendiz(self):
        self.assertIn("suporte", motivo("Analista de Suporte N2"))
        self.assertEqual(motivo("Head de Tecnologia"), "nível acima de pleno")
        self.assertEqual(motivo("Jovem Aprendiz TI"), "estágio")

    def test_linguagem_principal(self):
        self.assertIn("Java", motivo("Desenvolvedor Java Pleno"))
        self.assertIn("C#", motivo("Fullstack Developer Jr .Net C#"))
        self.assertIsNone(motivo("Desenvolvedor JavaScript"))
        self.assertIn("Java", motivo(descricao="Requisitos:\nExperiência sólida com Java e Spring Boot."))

    def test_alternativa_atendida_nao_elimina(self):
        self.assertIsNone(motivo(descricao="Experiência em back-end com Python, .NET ou Java."))

    def test_trilhas_separadas(self):
        trilhas = "JAVA:\nExperiência mínima de 1 ano em Java.\nPYTHON:\nExperiência mínima de 1 ano em Python."
        self.assertIsNone(motivo(descricao=trilhas))
        self.assertIn("Java", motivo(descricao="Experiência com Java.\nExperiência com React."))

    def test_diferencial_nao_elimina(self):
        self.assertIsNone(motivo(descricao="Diferenciais:\nExperiência com Java\nInglês avançado"))
        self.assertIsNone(motivo(descricao="Experiência com PHP será um diferencial."))

    def test_nao_eliminam(self):
        self.assertIsNone(motivo(descricao="Experiência com AWS, Azure, Kubernetes e Angular. Contratação PJ."))
        self.assertIsNone(motivo(descricao="Inglês intermediário para leitura."))

    def test_go_maiusculo_no_titulo(self):
        self.assertIn("Go", motivo(titulo="Software Engineer Pleno GO"))
        self.assertIsNone(motivo(titulo="Desenvolvedor Pleno - Goiânia, GO"))

    def test_remota_restrita_a_outro_pais(self):
        self.assertIn("país", motivo(descricao="A vaga é remota em tempo integral no Peru, com várias ferramentas."))
        self.assertIn("país", motivo(descricao="Vaga remota restrita ao Peru"))
        self.assertIsNone(motivo(descricao="Equipe com colegas no Peru e no Chile. Vaga remota no Brasil."))

    def test_ingles(self):
        self.assertIn("inglês", motivo(descricao="Requisitos: inglês avançado para reuniões."))
        self.assertIn("inglês", motivo(descricao="Fluent English is required."))
        self.assertIsNone(motivo(descricao="Fluent English is required.", perfil={**PERFIL, "ingles_avancado": True}))

    def test_regras_seguem_o_perfil(self):
        java = {"linguagens": {"principal": "Java", "dominadas": ["Spring"]}}
        self.assertIsNone(motivo("Desenvolvedor Java Pleno", perfil=java))
        self.assertIn("Python", motivo("Desenvolvedor Python Pleno", perfil=java))
        self.assertIsNone(motivo("Analista de Suporte N2", perfil=java))


if __name__ == "__main__":
    unittest.main()
