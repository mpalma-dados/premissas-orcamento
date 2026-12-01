"""DRE simplificada guiada por drivers macro.

Não pretende modelar uma empresa real: é um esqueleto de FP&A para mostrar
como cada premissa macro se propaga até o resultado. Ajuste os parâmetros
para o perfil do seu negócio.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

LINHAS_DRE = [
    "Receita líquida",
    "Custo variável",
    "Margem de contribuição",
    "Despesas fixas",
    "EBITDA",
    "Depreciação e amortização",
    "EBIT",
    "Despesa financeira",
    "Resultado antes do IR",
]


@dataclass
class Empresa:
    receita_base: float = 100_000_000.0  # receita líquida do ano corrente (R$)
    elasticidade_pib: float = 1.5  # volume cresce X vezes o PIB
    repasse_ipca: float = 0.9  # fração do IPCA repassada ao preço
    custo_variavel_pct: float = 0.55  # custo variável / receita no ano base
    parcela_custo_dolar: float = 0.30  # fração do custo variável atrelada ao dólar
    despesas_fixas: float = 25_000_000.0  # reajustadas pelo IPCA
    depreciacao: float = 5_000_000.0
    divida_liquida: float = 60_000_000.0
    spread_divida: float = 2.0  # p.p. acima da Selic (proxy do CDI)
    cambio_base: float = 5.50  # câmbio embutido no custo do ano corrente


def projetar(empresa: Empresa, ipca: float, selic: float, cambio: float, pib: float) -> pd.Series:
    """Projeta a DRE do ano-alvo. Taxas em % (ex.: 4.5 = 4,5%)."""
    volume = 1 + empresa.elasticidade_pib * pib / 100
    preco = 1 + empresa.repasse_ipca * ipca / 100
    receita = empresa.receita_base * volume * preco

    custo_base = empresa.receita_base * empresa.custo_variavel_pct * volume
    indice_custo = (1 - empresa.parcela_custo_dolar) * (1 + ipca / 100) + (
        empresa.parcela_custo_dolar * cambio / empresa.cambio_base
    )
    custo = custo_base * indice_custo

    margem = receita - custo
    fixas = empresa.despesas_fixas * (1 + ipca / 100)
    ebitda = margem - fixas
    ebit = ebitda - empresa.depreciacao
    desp_fin = empresa.divida_liquida * (selic + empresa.spread_divida) / 100
    lair = ebit - desp_fin

    valores = [receita, -custo, margem, -fixas, ebitda, -empresa.depreciacao, ebit, -desp_fin, lair]
    return pd.Series(valores, index=LINHAS_DRE)


def _macro(cenarios: pd.DataFrame, coluna: str | dict[str, str]) -> dict[str, float]:
    escolha = coluna if isinstance(coluna, dict) else {k: coluna for k in cenarios.index}
    return {
        "ipca": float(cenarios.loc["IPCA", escolha["IPCA"]]),
        "selic": float(cenarios.loc["Selic", escolha["Selic"]]),
        "cambio": float(cenarios.loc["Câmbio", escolha["Câmbio"]]),
        "pib": float(cenarios.loc["PIB", escolha["PIB"]]),
    }


def sensibilidade(
    empresa: Empresa, cenarios: pd.DataFrame, linha: str = "Resultado antes do IR"
) -> pd.DataFrame:
    """Gráfico de tornado: varia uma premissa por vez (baixo/alto), as demais no central."""
    central = projetar(empresa, **_macro(cenarios, "central"))[linha]
    resultados = []
    for chave in ["IPCA", "Selic", "Câmbio", "PIB"]:
        efeitos = {}
        for lado in ("baixo", "alto"):
            escolha = {k: "central" for k in cenarios.index}
            escolha[chave] = lado
            efeitos[lado] = projetar(empresa, **_macro(cenarios, escolha))[linha] - central
        resultados.append(
            {
                "indicador": chave,
                "efeito_baixo": efeitos["baixo"],
                "efeito_alto": efeitos["alto"],
                "amplitude": abs(efeitos["alto"] - efeitos["baixo"]),
            }
        )
    return pd.DataFrame(resultados).sort_values("amplitude").reset_index(drop=True)


def dre_cenarios(
    empresa: Empresa, cenarios: pd.DataFrame, linha: str = "Resultado antes do IR"
) -> tuple[pd.DataFrame, dict[str, dict[str, str]]]:
    """DRE em três colunas: estresse, central e favorável.

    Estresse = cada premissa no lado da faixa que piora o resultado da empresa
    (quem decide o lado é a própria sensibilidade, não uma regra fixa). É um
    teste de estresse conservador, não um cenário com probabilidade atribuída.
    """
    sens = sensibilidade(empresa, cenarios, linha).set_index("indicador")
    pior = {k: ("baixo" if sens.loc[k, "efeito_baixo"] < sens.loc[k, "efeito_alto"] else "alto")
            for k in sens.index}
    melhor = {k: ("alto" if v == "baixo" else "baixo") for k, v in pior.items()}

    tabela = pd.DataFrame(
        {
            "Estresse": projetar(empresa, **_macro(cenarios, pior)),
            "Central": projetar(empresa, **_macro(cenarios, "central")),
            "Favorável": projetar(empresa, **_macro(cenarios, melhor)),
        }
    )
    return tabela, {"Estresse": pior, "Favorável": melhor}
