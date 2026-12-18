# Radar de Vagas

[![Testes](https://github.com/GabrielMJS/radar-de-vagas/actions/workflows/testes.yml/badge.svg)](https://github.com/GabrielMJS/radar-de-vagas/actions/workflows/testes.yml)

Rotina em Python que busca vagas de tecnologia em várias fontes, dá uma nota de 0 a 100 para cada uma conforme o seu perfil e organiza as melhores numa planilha, com carta de apresentação pronta.

O programa **prepara** a candidatura, e o envio continua sendo seu.

```mermaid
flowchart LR
    A[Gupy, ATS, RSS<br>e outras fontes] --> B[Remove repetidas<br>e antigas]
    B --> C[Nota de 0 a 100]
    C --> D[Filtros<br>eliminatórios]
    D --> E[Carta e status]
    E --> F[(SQLite)]
    F --> G[Planilha Excel<br>e relatório]
```

## O que ele faz

- **Coleta** vagas da Gupy, de páginas de empresas (Greenhouse, Lever e Ashby), do Programathor, de feeds RSS e, opcionalmente, do Google Jobs.
- **Pontua** por cargo, tecnologias, nível e modalidade.
- **Descarta com motivo**: "Java obrigatório", "nível acima de pleno", "inglês avançado exigido".
- **Escreve a carta** a partir dos seus textos, citando só tecnologias que a vaga pede e que você tem.
- **Aponta lacunas**: mostra quais habilidades o mercado mais pede e faltam no seu perfil.

## Decisões técnicas

| Problema | Solução |
|---|---|
| Uma fonte trava e para a rotina inteira | Cada coletor roda numa thread com prazo máximo. Se falhar, as outras seguem e a falha entra no relatório |
| Rever sempre as mesmas vagas | As buscas vêm da mais nova para a mais antiga e param após 3 vagas conhecidas seguidas |
| "Git" casando com "di**git**al" | Texto normalizado e comparação por palavra inteira |
| "Python, .NET ou Java" eliminado por causa do Java | O filtro avalia frase a frase e aceita quando uma das alternativas está no perfil |
| Requisito "desejável" tratado como obrigatório | Blocos de diferenciais são ignorados pelos filtros |
| Planilha aberta no Excel na hora de salvar | As vagas ficam pendentes no SQLite e entram na execução seguinte |

## Como usar

Requer Python 3.11 ou mais recente.

```bash
git clone https://github.com/GabrielMJS/radar-de-vagas.git
cd radar-de-vagas
python -m venv venv
venv\Scripts\activate        # Linux e macOS: source venv/bin/activate
pip install -r requirements.txt
python main.py
```

Sem configurar nada, ele roda com um perfil fictício. Para usar o seu:

1. Copie `profile/perfil.exemplo.yaml` para `profile/perfil.yaml` e preencha.
2. Ajuste as buscas, o estado e as notas de corte em `config/rotina.yaml`.
3. Coloque seu currículo em `curriculo/curriculo.pdf`.

O perfil, o currículo, o banco e a planilha ficam fora do Git.

| Comando | O que faz |
|---|---|
| `python main.py` | Busca vagas e atualiza a planilha |
| `python main.py --abrir` | Também abre o relatório no final |
| `python candidatar.py` | Percorre as vagas prontas: abre cada uma, copia a carta e registra o que você fez |
| `python scripts/marcar.py <id> Enviada` | Atualiza o status de uma vaga |
| `python -m unittest discover -s tests` | Roda os testes |

No Windows, `scripts/agendar_rotina.ps1` agenda a execução diária e a rotina avisa quando encontra vagas. A cópia automática da carta também só funciona no Windows.

## Como a nota é calculada

| Critério | Pontos |
|---|---|
| Cargo no título | +30, +20 ou +10, conforme a prioridade |
| Cada tecnologia do perfil | +6, até 36 |
| Nível desejado no título | +15 |
| Remoto ou na região aceita | +10 |
| Nível indesejado no título | −40 |
| Presencial fora da região | −40 |
| Senioridade acima do perfil no título | −50 |
| Muitos anos de experiência na descrição | −20 |
| Linguagem principal fora do perfil | −50 |

Com 55 ou mais, a vaga fica "Pronta para envio". De 45 a 54, "Revisar manualmente".

## Estrutura

```text
collectors/   uma fonte de vagas por arquivo
matching/     nota e filtros eliminatórios
rotina/       carta, planilha, relatório e lacunas
storage/      banco SQLite
config/       buscas, empresas, feeds e habilidades
profile/      perfil do candidato
tests/        testes automatizados, sem acesso à rede
```

## Limites

- Os filtros são regras de texto, não IA: frases incomuns podem passar ou ser descartadas por engano.
- As fontes mudam sem aviso, e um coletor pode parar de funcionar até ser ajustado.
- Use com moderação e respeite os termos de cada site. A frequência das execuções é responsabilidade sua.

## Licença

[MIT](LICENSE)
