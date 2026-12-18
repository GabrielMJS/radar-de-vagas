import re
from pathlib import Path

import yaml

from rotina.caminhos import arquivo_pessoal
from storage.db import normalizar_texto

PONTOS_TIER1 = 30
PONTOS_TIER2 = 20
PONTOS_TIER3 = 10
PONTOS_POR_TECH = 6
TETO_PONTOS_TECH = 36  # evita que vagas com listas enormes de tecnologias saturem o score
BONUS_NIVEL_DESEJADO = 15
PENALIDADE_NIVEL_INDESEJADO = 40
BONUS_MODALIDADE_COMPATIVEL = 10
PENALIDADE_MODALIDADE_INCOMPATIVEL = 40

MODALIDADE_REMOTA = "Remoto"
MODALIDADE_LOCAL_ACEITO = "Região aceita"
MODALIDADE_FORA = "Presencial/Híbrido fora da região"
MODALIDADE_INDEFINIDA = "Modalidade não informada"
PENALIDADE_SENIORIDADE_TITULO = 50
PENALIDADE_SENIORIDADE_DESCRICAO = 20
PENALIDADE_STACK_FORA_DO_PERFIL = 50  # linguagem principal fora do perfil: fica abaixo do corte


def carregar_perfil(caminho: Path | None = None) -> dict:
    with open(caminho or arquivo_pessoal("perfil"), "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _todas_techs(perfil: dict) -> list[str]:
    stack = perfil.get("stack", {})
    techs = []
    for categoria in stack.values():
        techs.extend(categoria)
    return techs


def normalizar_titulo(titulo: str) -> str:
    """
    Normaliza o título tirando marcas de gênero neutro, para que "Desenvolvedor(a) Back-End",
    "Pessoa Desenvolvedora Backend" e "Engenheira de Software" casem com os cargos do perfil.
    """
    sem_marcas = re.sub(r"\((?:a|o|e|as|os|es)\)", "", titulo or "", flags=re.IGNORECASE)
    texto = normalizar_texto(sem_marcas)
    texto = re.sub(r"\bpessoa\s+", "", texto)
    texto = re.sub(r"\bdesenvolvedora\b", "desenvolvedor", texto)
    return re.sub(r"\bengenheira\b", "engenheiro", texto)


def contem_termo(texto_normalizado: str, termo: str) -> bool:
    # Texto e termo passam pela mesma normalização (sem acento, hífen ou pontuação),
    # e o casamento é por palavra inteira: "Git" não casa com "digital" nem "Vite" com "convite".
    termo_normalizado = normalizar_texto(termo)
    if not termo_normalizado:
        return False
    return re.search(rf"\b{re.escape(termo_normalizado)}\b", texto_normalizado) is not None


def contem_algum(texto_normalizado: str, termos: list[str]) -> bool:
    return any(contem_termo(texto_normalizado, termo) for termo in termos)


def avaliar_modalidade(vaga: dict, perfil: dict) -> str:
    """
    Remoto em qualquer lugar ou presencial/híbrido só nos `locais_aceitos` do perfil. A modalidade é lida da
    localização e do título; a descrição fica de fora porque frases como "não é remoto"
    gerariam falso positivo.
    """
    regras = perfil.get("modalidade", {})
    localizacao = normalizar_texto(vaga.get("localizacao") or "")
    titulo = normalizar_titulo(vaga.get("titulo") or "")

    if contem_algum(f"{localizacao} {titulo}", regras.get("termos_remoto", [])):
        return MODALIDADE_REMOTA
    if contem_algum(localizacao, regras.get("locais_aceitos", [])):
        return MODALIDADE_LOCAL_ACEITO

    genericos = {normalizar_texto(t) for t in regras.get("locais_genericos", [])}
    if not localizacao or localizacao in genericos:
        return MODALIDADE_INDEFINIDA
    return MODALIDADE_FORA


def calcular_match(vaga: dict, perfil: dict) -> int:
    titulo = normalizar_titulo(vaga.get("titulo") or "")
    descricao = normalizar_texto(vaga.get("descricao") or "")
    texto_completo = f"{titulo} {descricao}"

    score = 0

    cargos = perfil.get("cargos_prioritarios", {})
    if contem_algum(titulo, cargos.get("tier1", [])):
        score += PONTOS_TIER1
    elif contem_algum(titulo, cargos.get("tier2", [])):
        score += PONTOS_TIER2
    elif contem_algum(titulo, cargos.get("tier3", [])):
        score += PONTOS_TIER3

    techs_encontradas = sum(1 for tech in _todas_techs(perfil) if contem_termo(texto_completo, tech))
    score += min(techs_encontradas * PONTOS_POR_TECH, TETO_PONTOS_TECH)

    if contem_algum(titulo, perfil.get("termos_nivel_indesejado", [])):
        score -= PENALIDADE_NIVEL_INDESEJADO
    elif contem_algum(titulo, perfil.get("termos_nivel_desejado", [])):
        score += BONUS_NIVEL_DESEJADO

    modalidade = avaliar_modalidade(vaga, perfil)
    if modalidade in (MODALIDADE_REMOTA, MODALIDADE_LOCAL_ACEITO):
        score += BONUS_MODALIDADE_COMPATIVEL
    elif modalidade == MODALIDADE_FORA:
        score -= PENALIDADE_MODALIDADE_INCOMPATIVEL

    # Senioridade no título é quase sempre eliminatória. Na descrição, termos como "sênior"
    # ou "gerente" costumam ser só contexto, então lá só pesa a exigência de anos de experiência.
    if contem_algum(titulo, perfil.get("termos_senioridade_excessiva", [])):
        score -= PENALIDADE_SENIORIDADE_TITULO
    elif contem_algum(descricao, perfil.get("termos_senioridade_descricao", [])):
        score -= PENALIDADE_SENIORIDADE_DESCRICAO

    if contem_algum(titulo, perfil.get("stack_fora_do_perfil", [])):
        score -= PENALIDADE_STACK_FORA_DO_PERFIL

    return max(0, min(score, 100))
