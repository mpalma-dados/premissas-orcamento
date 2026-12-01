"""Gráficos Plotly com um estilo único e discreto para todo o app."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

# Paleta categórica validada para daltonismo (ordem fixa) + par divergente.
AZUL = "#2a78d6"
LARANJA = "#eb6834"
VERMELHO = "#e34948"
CINZA_GRADE = "#e8e7e3"
TEXTO = "#0b0b0b"
TEXTO_2 = "#52514e"
FAIXA = "rgba(42, 120, 214, 0.10)"


def fmt_num(valor: float, casas: int = 2) -> str:
    """1234.5 -> '1.234,50' (padrão brasileiro)."""
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "§").replace(".", ",").replace("§", ".")


def _layout(fig: go.Figure, titulo: str, eixo_y: str, altura: int = 380) -> go.Figure:
    fig.update_layout(
        title={"text": titulo, "x": 0, "font": {"size": 16, "color": TEXTO}},
        height=altura,
        margin={"l": 10, "r": 30, "t": 60, "b": 10},
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font={"color": TEXTO_2, "size": 13},
        legend={"orientation": "h", "y": 1.02, "x": 1, "xanchor": "right", "yanchor": "bottom"},
        hoverlabel={"bgcolor": "white", "font_color": TEXTO},
        separators=",.",
    )
    fig.update_xaxes(showgrid=False, linecolor=CINZA_GRADE, ticks="")
    fig.update_yaxes(title=eixo_y, gridcolor=CINZA_GRADE, zeroline=False, linecolor=CINZA_GRADE)
    return fig


def premissa_vs_realizado(erros: pd.DataFrame, rotulo: str, unidade: str) -> go.Figure:
    fig = go.Figure()
    for coluna, nome, cor, traco in (
        ("premissa", "Premissa (Focus no corte)", AZUL, "dot"),
        ("realizado", "Realizado", LARANJA, "solid"),
    ):
        fig.add_trace(
            go.Scatter(
                x=erros["ano"],
                y=erros[coluna],
                name=nome,
                mode="lines+markers",
                line={"color": cor, "width": 2, "dash": traco},
                marker={"size": 8, "color": cor, "line": {"color": "white", "width": 2}},
                hovertemplate=f"%{{y:.2f}} {unidade}<extra>{nome}</extra>",
            )
        )
    fig.update_layout(hovermode="x unified")
    return _layout(fig, f"{rotulo}: o que o mercado projetava × o que aconteceu", unidade)


def barras_erro(
    erros: pd.DataFrame, q_baixo: float, q_alto: float, unidade_erro: str, cobertura: int
) -> go.Figure:
    cores = [VERMELHO if e > 0 else AZUL for e in erros["erro"]]
    fig = go.Figure(
        go.Bar(
            x=erros["ano"],
            y=erros["erro"],
            marker={"color": cores, "cornerradius": 4},
            hovertemplate=f"%{{x}}: %{{y:+.2f}} {unidade_erro}<extra></extra>",
            showlegend=False,
        )
    )
    fig.add_hrect(y0=q_baixo, y1=q_alto, fillcolor=FAIXA, line_width=0, layer="below")
    fig.add_hline(y=0, line={"color": TEXTO_2, "width": 1})
    fig.add_annotation(
        x=1, xref="paper", y=q_alto, text=f"faixa de {cobertura}% dos anos",
        showarrow=False, xanchor="right", yanchor="bottom", font={"size": 12, "color": TEXTO_2},
    )
    fig.update_layout(bargap=0.25)
    return _layout(
        fig,
        "Erro da premissa por ano (vermelho = realizado acima; azul = abaixo)",
        f"Erro ({unidade_erro})",
        altura=340,
    )


def faixa_premissa(linha: pd.Series, rotulo: str, unidade: str) -> go.Figure:
    """Mini-gráfico de faixa: baixo — central — alto, com o Focus atual marcado."""
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=[linha["baixo"], linha["alto"]], y=[0, 0], mode="lines",
            line={"color": AZUL, "width": 10}, opacity=0.25, hoverinfo="skip", showlegend=False,
        )
    )
    pontos = [("Baixo", linha["baixo"]), ("Central", linha["central"]), ("Alto", linha["alto"])]
    fig.add_trace(
        go.Scatter(
            x=[v for _, v in pontos], y=[0, 0, 0], mode="markers+text",
            marker={"size": [10, 16, 10], "color": AZUL, "line": {"color": "white", "width": 2}},
            text=[fmt_num(v) for _, v in pontos],
            textposition=["top center", "bottom center", "top center"],
            textfont={"color": TEXTO, "size": 13},
            customdata=[n for n, _ in pontos],
            hovertemplate=f"%{{customdata}}: %{{x:.2f}} {unidade}<extra></extra>",
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[linha["focus_atual"]], y=[0], mode="markers",
            marker={"symbol": "line-ns", "size": 14, "line": {"color": LARANJA, "width": 3}},
            hovertemplate=f"Focus atual: %{{x:.2f}} {unidade}<extra></extra>", showlegend=False,
        )
    )
    fig.update_yaxes(visible=False, range=[-1.3, 1.3])
    fig = _layout(fig, rotulo, "", altura=170)
    fig.update_layout(margin={"l": 10, "r": 10, "t": 40, "b": 10})
    fig.update_xaxes(title=unidade, showgrid=True, gridcolor=CINZA_GRADE)
    return fig


def tornado(sens: pd.DataFrame, rotulos: dict[str, str]) -> go.Figure:
    nomes = [rotulos[k] for k in sens["indicador"]]
    fig = go.Figure()
    for coluna, nome, cor in (
        ("efeito_baixo", "Premissa no limite baixo", AZUL),
        ("efeito_alto", "Premissa no limite alto", LARANJA),
    ):
        fig.add_trace(
            go.Bar(
                y=nomes, x=sens[coluna] / 1e6, name=nome, orientation="h",
                marker={"color": cor, "cornerradius": 4},
                hovertemplate="%{y}: %{x:+.2f} R$ mi<extra>" + nome + "</extra>",
            )
        )
    fig.add_vline(x=0, line={"color": TEXTO_2, "width": 1})
    fig.update_layout(barmode="overlay", bargap=0.35)
    fig = _layout(fig, "Impacto de cada premissa no resultado antes do IR", "", altura=360)
    fig.update_layout(
        legend={"orientation": "h", "y": -0.28, "x": 0, "xanchor": "left", "yanchor": "top"},
        margin={"l": 10, "r": 20, "t": 50, "b": 10},
    )
    fig.update_xaxes(title="Variação vs. cenário central (R$ milhões)", gridcolor=CINZA_GRADE,
                     showgrid=True)
    return fig
