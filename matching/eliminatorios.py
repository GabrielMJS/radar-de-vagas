"""Filtros eliminatórios. Devolvem o motivo do descarte.

Regra geral: só elimina quando a exigência está clara. Informação ausente nunca elimina, e
"Python, .NET ou Java" continua valendo para quem atende por uma das alternativas.
"""
import html
import re

NIVEL_ACIMA = re.compile(r"(?i)\b(s[eê]nior|sr|staff|principal|tech lead|lead|l[ií]der|especialista|arquitet[oa]|architect|gerente|manager|coordenador[a]?|head)\b")
NIVEL_ACEITO = re.compile(r"(?i)\b(j[uú]nior|jr|pleno|pl|trainee|mid)\b|all levels|todos os n[ií]veis")
ESTAGIO = re.compile(r"(?i)\b(est[aá]gio|estagi[aá]ri[oa]|intern|internship|aprendiz)\b")

# Linguagens reconhecidas como exigência. As que o perfil declara em `linguagens` são ignoradas.
LINGUAGENS = {
    "Java/Spring": r"\bjava\b|\bspring\b",
    "C#/.NET": r"c#|\.net\b|\bdotnet\b",
    "PHP": r"\bphp\b|\blaravel\b",
    "Python": r"\bpython\b",
    "Go": r"\bgolang\b|(?<![-,])(?<![-,] )\b(?:Go|GO)\b(?=\s*(\)|/|,|$|developer|engineer))",
}
EXIGENCIA = re.compile(r"(?i)experi[eê]ncia|dom[ií]nio|conhecimento (s[oó]lido|avan[cç]ado)|obrigat[oó]ri|required|proficien|strong|anos|years")
OPCIONAIS = re.compile(r"(?i)(diferencia(l|is)|desej[aá]ve(l|is)|ser[aá] um plus|nice[ -]to[ -]have|preferred|bonus points)")
# Vaga remota que só aceita residentes de outro país (o candidato mora no Brasil).
OUTRO_PAIS = r"(peru|argentina|m[eé]xico|col[oô]mbia|chile|uruguai|paraguai|portugal|espanha|estados unidos|eua|canad[aá]|[ií]ndia|pol[oô]nia)"
RESTRITA_PAIS = re.compile(
    r"(?i)(restrit[ao]s?\s+(ao|[aà]|aos|[aà]s)\s+(pa[ií]s(es)?\s+)?" + OUTRO_PAIS + r"|"
    r"remot[ao]\s+(em\s+tempo\s+integral\s+)?(no|na|em|do|da)\s+" + OUTRO_PAIS + r"|"
    r"(must|need to)\s+(reside|live|be located)\s+(in|within)\s+(the\s+)?" + OUTRO_PAIS + r"|"
    r"remote\s*\(\s*" + OUTRO_PAIS + r"\s*\))"
)
INGLES = re.compile(
    r"(?i)ingl[eê]s\s*[:\-–(]?\s*(n[ií]vel\s+)?(avan[cç]ado|fluente)|(avan[cç]ado|fluente)\s+(em|no)\s+ingl[eê]s|"
    r"(advanced|fluent)\s+(level\s+of\s+)?english|english\s*[:\-–(]?\s*(level\s*)?(advanced|fluent|c1|c2)"
)


def _frases(descricao: str) -> list[str]:
    texto = html.unescape(descricao or "")
    texto = re.sub(r"(?i)</(p|li|h\d|div)>|<br\s*/?>", "\n", texto)
    texto = re.sub(r"<[^>]+>", " ", texto)
    return [f.strip() for f in re.split(r"[\n;•●]|\.(?=\s|$)", texto) if f.strip()]


def _frases_obrigatorias(descricao: str) -> list[str]:
    """Ignora o que vem num bloco de diferenciais/desejáveis."""
    obrigatorias, opcional = [], False
    for frase in _frases(descricao):
        if re.search(r"(?i)^\W*(requisitos|requirements|obrigat|o que (esperamos|buscamos)|qualifica)", frase):
            opcional = False
        if OPCIONAIS.search(frase):
            opcional = opcional or len(frase) < 60  # título de seção; frase longa é um item isolado
            continue
        if not opcional:
            obrigatorias.append(frase)
    return obrigatorias


SUPORTE = re.compile(r"(?i)\b(suporte|support|service desk|help ?desk)\b")


def _padrao_termos(termos: list[str]) -> re.Pattern:
    """Casa qualquer um dos termos como palavra inteira; lista vazia não casa com nada."""
    if not termos:
        return re.compile(r"(?!)")
    return re.compile(r"(?i)(?<!\w)(" + "|".join(re.escape(t) for t in termos) + r")(?!\w)")


def motivo_eliminacao(vaga: dict, perfil: dict) -> str | None:
    """`perfil["linguagens"]`: `principal` (salva vagas com trilhas separadas) e `dominadas`
    (qualquer uma delas na mesma frase salva a vaga)."""
    linguagens = perfil.get("linguagens", {})
    principal = linguagens.get("principal") or ""
    dominadas = [t for t in [principal, *linguagens.get("dominadas", [])] if t]
    tem, trilha = _padrao_termos(dominadas), _padrao_termos([principal] if principal else [])
    fora = {
        nome: padrao for nome, padrao in LINGUAGENS.items()
        if not any(re.search(padrao, t, 0 if nome == "Go" else re.I) for t in dominadas)
    }
    titulo = vaga.get("titulo") or ""
    if ESTAGIO.search(titulo):
        return "estágio"
    if perfil.get("descartar_suporte", False) and SUPORTE.search(titulo):
        return "vaga de suporte, fora do foco"
    if NIVEL_ACIMA.search(titulo) and not NIVEL_ACEITO.search(titulo):
        return "nível acima de pleno"
    for nome, padrao in fora.items():
        flags = 0 if nome == "Go" else re.I
        if re.search(padrao, titulo, flags) and not tem.search(titulo):
            return f"{nome} como linguagem principal"
    frases = _frases_obrigatorias(vaga.get("descricao"))
    # Vaga com trilhas separadas ("Java: ... / Python: ...") aceita quem atende a trilha da linguagem principal.
    atende_trilha = any(trilha.search(f) and EXIGENCIA.search(f) for f in frases)
    for nome, padrao in fora.items() if not atende_trilha else ():
        flags = 0 if nome == "Go" else re.I
        for frase in frases:
            if re.search(padrao, frase, flags) and EXIGENCIA.search(frase) and not tem.search(frase):
                return f"{nome} obrigatório"
    if RESTRITA_PAIS.search(f"{vaga.get('localizacao') or ''}. {vaga.get('descricao') or ''}"):
        return "vaga remota restrita a outro país"
    if not perfil.get("ingles_avancado", False) and any(INGLES.search(f) for f in frases):
        return "inglês avançado/fluente exigido"
    return None
