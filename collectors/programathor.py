import re

from bs4 import BeautifulSoup

from collectors._comum import Parada, agora_iso, baixar, pausa_educada

BASE_URL = "https://programathor.com.br"
# A busca por texto do site é ignorada no servidor; como o Programathor só publica vagas de
# tecnologia, lemos as páginas mais recentes da listagem geral e deixamos o score filtrar.
PAGINAS = 3


def _montar_vaga(link) -> dict | None:
    titulo_el = link.select_one("h3")
    if not titulo_el:
        return None
    titulo = titulo_el.get_text(" ", strip=True)
    if titulo.lower().startswith("vencida"):
        return None  # o site mantém vagas expiradas na listagem, marcadas com "Vencida"
    infos = [s.get_text(" ", strip=True) for s in link.select(".cell-list-content-icon span")]
    tags = [t.get_text(strip=True) for t in link.select(".tag-list")]
    return {
        "titulo": titulo,
        "empresa": infos[0] if infos else "",
        "localizacao": infos[1] if len(infos) > 1 else "",
        # Porte, nível, contrato e tags de tecnologia são o que o card oferece como "descrição".
        "descricao": " ".join(infos[2:] + tags),
        "url": BASE_URL + link["href"],
        "fonte": "Programathor",
        "data_coleta": agora_iso(),
        "data_publicacao": "",
    }


def coletar(termos_busca: list[str] | None = None) -> list[dict]:
    vagas = {}
    parada = Parada("programathor")
    for pagina in range(1, PAGINAS + 1):
        url = f"{BASE_URL}/jobs" if pagina == 1 else f"{BASE_URL}/jobs/page/{pagina}"
        resp = baixar(url)
        if resp is None:
            break
        soup = BeautifulSoup(resp.text, "html.parser")
        for link in soup.find_all("a", href=re.compile(r"^/jobs/\d+")):
            vaga = _montar_vaga(link)
            if not vaga or vaga["url"] in vagas:
                continue
            if parada.ver(vaga):
                return list(vagas.values())  # daqui para trás a listagem só tem vagas já vistas
            vagas[vaga["url"]] = vaga
        pausa_educada()
    return list(vagas.values())
