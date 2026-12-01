"""Erro histórico do Focus e construção de faixas de premissas.

Ideia central: para cada ano Y, qual era a mediana do Focus no momento em que
as empresas fecham o orçamento (ex.: fim de novembro de Y-1)? Comparando esse
número com o realizado de Y, temos a distribuição empírica do erro de
premissa, que vira as faixas baixa/central/alta do próximo orçamento.
"""

from __future__ import annotations

import pandas as pd

from .config import INDICADORES


def premissas_no_corte(
    focus: pd.DataFrame, mes_corte: int = 11, defasagem: int = 1, janela_dias: int = 60
) -> pd.DataFrame:
    """Mediana do último relatório Focus publicado até o fim do mês de corte.

    defasagem=1 -> corte no ano anterior ao ano-alvo (orçamento);
    defasagem=0 -> corte no próprio ano-alvo (reforecast).
    janela_dias evita usar um relatório velho demais caso falte dado no período.
    """
    df = focus.copy()
    ano_corte = df["ano_ref"].astype(int) - defasagem
    corte = pd.to_datetime(
        pd.DataFrame({"year": ano_corte, "month": mes_corte, "day": 1})
    ) + pd.offsets.MonthEnd(0)
    df = df[(df["data"] <= corte) & (df["data"] > corte - pd.Timedelta(days=janela_dias))]
    if df.empty:
        return pd.DataFrame(columns=["indicador", "ano", "data_premissa", "premissa"])
    ultimos = df.loc[df.groupby(["indicador", "ano_ref"])["data"].idxmax()]
    return (
        ultimos.rename(columns={"ano_ref": "ano", "data": "data_premissa", "mediana": "premissa"})
        [["indicador", "ano", "data_premissa", "premissa"]]
        .sort_values(["indicador", "ano"])
        .reset_index(drop=True)
    )


def calcular_erros(premissas: pd.DataFrame, realizados: pd.DataFrame) -> pd.DataFrame:
    """erro = realizado - premissa (p.p.), ou variação relativa em % para o câmbio.

    Erro positivo = o realizado veio ACIMA do que o mercado projetava.
    """
    df = premissas.merge(realizados, on=["indicador", "ano"], how="inner")
    tipo = df["indicador"].map(lambda k: INDICADORES[k]["tipo_erro"])
    df["erro"] = (df["realizado"] - df["premissa"]).where(
        tipo == "pp", (df["realizado"] / df["premissa"] - 1) * 100
    )
    df["tipo_erro"] = tipo
    return df.sort_values(["indicador", "ano"]).reset_index(drop=True)


def resumir_erros(erros: pd.DataFrame, cobertura: float = 0.8) -> pd.DataFrame:
    """Estatísticas por indicador. cobertura=0.8 -> faixa entre os percentis 10 e 90."""
    q_baixo, q_alto = (1 - cobertura) / 2, 1 - (1 - cobertura) / 2

    def _resumo(g: pd.DataFrame) -> pd.Series:
        e = g["erro"]
        pior = g.loc[e.abs().idxmax()]
        return pd.Series(
            {
                "anos": int(e.count()),
                "vies_medio": e.mean(),
                "vies_mediano": e.median(),
                "erro_abs_medio": e.abs().mean(),
                "desvio": e.std(),
                "q_baixo": e.quantile(q_baixo),
                "q_alto": e.quantile(q_alto),
                "pct_anos_acima": (e > 0).mean() * 100,
                "pior_ano": int(pior["ano"]),
                "pior_erro": pior["erro"],
            }
        )

    return erros.groupby("indicador")[["ano", "erro"]].apply(_resumo)


def ano_alvo_padrao(focus: pd.DataFrame) -> int:
    """O próximo ano em relação ao último relatório Focus disponível."""
    return int(focus["data"].max().year) + 1


def premissa_atual(focus: pd.DataFrame, ano_alvo: int) -> pd.DataFrame:
    """Mediana mais recente do Focus para o ano-alvo, por indicador."""
    df = focus[focus["ano_ref"] == ano_alvo]
    if df.empty:
        return pd.DataFrame(columns=["indicador", "data", "mediana"])
    return df.loc[df.groupby("indicador")["data"].idxmax(), ["indicador", "data", "mediana"]]


def montar_cenarios(
    atual: pd.DataFrame, resumo: pd.DataFrame, ajustar_vies: bool = False
) -> pd.DataFrame:
    """Faixa baixa/central/alta = Focus atual deslocado pelos percentis do erro histórico."""
    linhas = []
    for _, linha in atual.iterrows():
        chave = linha["indicador"]
        if chave not in resumo.index:
            continue
        r = resumo.loc[chave]
        base = float(linha["mediana"])
        desloc_central = float(r["vies_mediano"]) if ajustar_vies else 0.0

        if INDICADORES[chave]["tipo_erro"] == "pp":
            aplicar = lambda erro: base + erro  # noqa: E731
        else:
            aplicar = lambda erro: base * (1 + erro / 100)  # noqa: E731

        linhas.append(
            {
                "indicador": chave,
                "focus_atual": base,
                "data_focus": linha["data"],
                "baixo": aplicar(float(r["q_baixo"])),
                "central": aplicar(desloc_central),
                "alto": aplicar(float(r["q_alto"])),
                "anos_historico": int(r["anos"]),
            }
        )
    return pd.DataFrame(linhas).set_index("indicador") if linhas else pd.DataFrame()
