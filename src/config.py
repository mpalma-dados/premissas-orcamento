"""Definições dos indicadores macro usados como premissa de orçamento.

Cada indicador liga duas fontes do Banco Central:
- Focus (expectativas anuais do mercado), via API Olinda/OData;
- SGS (valor efetivamente realizado), via API BCData/SGS.

As definições seguem o FAQ do Focus: câmbio e Selic são o valor no último
dia do ano; IPCA e PIB são a variação anual em relação ao ano anterior.
"""

from pathlib import Path

PASTA_RAIZ = Path(__file__).resolve().parent.parent
PASTA_DADOS = PASTA_RAIZ / "data"

ARQ_FOCUS = PASTA_DADOS / "focus.csv"
ARQ_REALIZADOS = PASTA_DADOS / "realizados.csv"
ARQ_METADADOS = PASTA_DADOS / "metadados.json"

# Primeiro ano com relatórios Focus anuais consistentes.
ANO_INICIO = 2001

INDICADORES: dict[str, dict] = {
    "IPCA": {
        "rotulo": "IPCA",
        "unidade": "% a.a.",
        # Nomes que o indicador já teve na API do Focus (a API mudou nomes ao longo do tempo).
        "nomes_focus": ["IPCA"],
        "sgs": 433,  # IPCA - variação mensal (%)
        "agregacao": "acumulado_mensal",
        "tipo_erro": "pp",  # erro em pontos percentuais
        "casas": 2,
    },
    "Selic": {
        "rotulo": "Selic (fim de ano)",
        "unidade": "% a.a.",
        "nomes_focus": ["Selic", "Meta para taxa over-selic"],
        "sgs": 432,  # Meta Selic definida pelo Copom (diária)
        "agregacao": "ultimo",
        "tipo_erro": "pp",
        "casas": 2,
    },
    "Câmbio": {
        "rotulo": "Câmbio (fim de ano)",
        "unidade": "R$/US$",
        "nomes_focus": ["Câmbio", "Taxa de câmbio"],
        "sgs": 1,  # Dólar comercial (PTAX venda), diário
        "agregacao": "ultimo",
        "tipo_erro": "pct",  # erro relativo, em %
        "casas": 2,
    },
    "PIB": {
        "rotulo": "PIB (crescimento real)",
        "unidade": "% a.a.",
        "nomes_focus": ["PIB Total"],
        "sgs": 7326,  # PIB - taxa de variação real no ano
        "agregacao": "anual",
        "tipo_erro": "pp",
        "casas": 2,
    },
}
