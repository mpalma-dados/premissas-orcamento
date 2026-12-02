"""Premissas macro para o orçamento: quanto o mercado erra e o que isso muda na DRE.

Rode com:  streamlit run app.py
"""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from src import graficos as g
from src.analise import (
    ano_alvo_padrao,
    calcular_erros,
    montar_cenarios,
    premissa_atual,
    premissas_no_corte,
    resumir_erros,
)
from src.config import ARQ_FOCUS, ARQ_METADADOS, ARQ_REALIZADOS, INDICADORES
from src.dre import Empresa, dre_cenarios, sensibilidade

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
ROTULOS = {k: v["rotulo"] for k, v in INDICADORES.items()}

st.set_page_config(page_title="Premissas para o Orçamento", page_icon="📊", layout="wide")


# --------------------------------------------------------------------------- #
# Dados
# --------------------------------------------------------------------------- #
@st.cache_data(ttl=3600)
def carregar() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    focus = pd.read_csv(ARQ_FOCUS, parse_dates=["data"])
    realizados = pd.read_csv(ARQ_REALIZADOS)
    meta = json.loads(ARQ_METADADOS.read_text(encoding="utf-8")) if ARQ_METADADOS.exists() else {}
    return focus, realizados, meta


if not (ARQ_FOCUS.exists() and ARQ_REALIZADOS.exists()):
    st.error("Ainda não há dados em `data/`.")
    st.markdown("Rode a coleta uma vez antes de abrir o app:\n\n```bash\npython -m src.coleta\n```")
    st.stop()

focus, realizados, meta = carregar()
ano_alvo = ano_alvo_padrao(focus)

# --------------------------------------------------------------------------- #
# Barra lateral
# --------------------------------------------------------------------------- #
with st.sidebar:
    st.header("⚙️ Parâmetros")
    st.markdown("**Quando a premissa é definida?**")
    mes_corte = st.selectbox(
        "Mês do relatório Focus usado", range(1, 13), index=10,
        format_func=lambda m: MESES[m - 1].capitalize(),
        help="Usa o último relatório publicado até o fim desse mês.",
    )
    momento = st.radio(
        "Ano do corte",
        ["Ano anterior (orçamento)", "Próprio ano (reforecast)"],
        help="Orçamento: a premissa de 2025 é a que o mercado projetava em nov/2024.",
    )
    defasagem = 1 if momento.startswith("Ano anterior") else 0

    anos_disp = sorted(realizados["ano"].unique())
    ano_min = st.slider(
        "Histórico a partir de", int(anos_disp[0]) + 1, int(anos_disp[-1]) - 4, 2002,
        help="Retire anos de crise se quiser uma faixa menos conservadora.",
    )
    cobertura = st.select_slider("Cobertura da faixa", [50, 70, 80, 90], value=80,
                                 format_func=lambda c: f"{c}% dos anos")
    ajustar_vies = st.checkbox(
        "Corrigir o viés histórico no cenário central",
        help="Desloca o central pelo erro mediano histórico, em vez de usar o Focus puro.",
    )
    st.divider()
    st.caption(
        f"Fonte: Banco Central do Brasil (Focus e SGS). "
        f"Último relatório Focus: {meta.get('ultimo_relatorio_focus', '—')}."
    )

premissas = premissas_no_corte(focus, mes_corte=mes_corte, defasagem=defasagem)
erros = calcular_erros(premissas, realizados)
erros = erros[erros["ano"] >= ano_min]
resumo = resumir_erros(erros, cobertura=cobertura / 100)
atual = premissa_atual(focus, ano_alvo)
cenarios = montar_cenarios(atual, resumo, ajustar_vies=ajustar_vies)

# --------------------------------------------------------------------------- #
# Cabeçalho
# --------------------------------------------------------------------------- #
st.title(f"📊 Premissas macro para o orçamento {ano_alvo}")
st.markdown(
    f"Quanto o mercado (Boletim Focus) errou ao projetar IPCA, Selic, câmbio e PIB "
    f"**em {MESES[mes_corte - 1]} do {'ano anterior' if defasagem else 'próprio ano'}**, "
    f"e o que esse erro histórico sugere como faixa de premissas para {ano_alvo}."
)

aba_erro, aba_premissas, aba_dre, aba_metodo = st.tabs(
    ["📉 Quanto o mercado erra?", f"🎯 Premissas {ano_alvo}", "🧮 Impacto na DRE", "ℹ️ Metodologia"]
)

# --------------------------------------------------------------------------- #
# Aba 1: erro histórico
# --------------------------------------------------------------------------- #
with aba_erro:
    chave = st.radio("Indicador", list(INDICADORES), horizontal=True,
                     format_func=lambda k: ROTULOS[k], label_visibility="collapsed")
    cfg = INDICADORES[chave]
    dados = erros[erros["indicador"] == chave]
    un_erro = "p.p." if cfg["tipo_erro"] == "pp" else "%"

    if dados.empty:
        st.warning("Sem anos suficientes com premissa e realizado para esse recorte.")
    else:
        r = resumo.loc[chave]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Erro médio (viés)", f"{g.fmt_num(r['vies_medio'])} {un_erro}",
                  help="Positivo: o realizado costuma vir acima da projeção.")
        c2.metric("Erro absoluto médio", f"{g.fmt_num(r['erro_abs_medio'])} {un_erro}")
        c3.metric("Anos com realizado acima", f"{g.fmt_num(r['pct_anos_acima'], 0)}%")
        c4.metric("Maior erro", f"{g.fmt_num(r['pior_erro'])} {un_erro}",
                  help=f"Em {r['pior_ano']}.")

        direcao = "acima" if r["vies_medio"] > 0 else "abaixo"
        st.info(
            f"De {int(dados['ano'].min())} a {int(dados['ano'].max())}, o {cfg['rotulo']} realizado "
            f"ficou em média **{g.fmt_num(abs(r['vies_medio']))} {un_erro} {direcao}** da premissa. "
            f"Em {cobertura}% dos anos o erro ficou entre **{g.fmt_num(r['q_baixo'])} {un_erro}** e "
            f"**{g.fmt_num(r['q_alto'])} {un_erro}**: essa é a largura honesta da sua premissa."
        )

        st.plotly_chart(g.premissa_vs_realizado(dados, cfg["rotulo"], cfg["unidade"]),
                        width="stretch")
        st.plotly_chart(g.barras_erro(dados, r["q_baixo"], r["q_alto"], un_erro, cobertura),
                        width="stretch")

        with st.expander("Ver tabela ano a ano"):
            tabela = dados[["ano", "data_premissa", "premissa", "realizado", "erro"]].copy()
            tabela["data_premissa"] = tabela["data_premissa"].dt.strftime("%d/%m/%Y")
            st.dataframe(
                tabela.rename(columns={"ano": "Ano", "data_premissa": "Relatório Focus",
                                       "premissa": "Premissa", "realizado": "Realizado",
                                       "erro": f"Erro ({un_erro})"}),
                hide_index=True, width="stretch",
                column_config={"Ano": st.column_config.NumberColumn(format="%d")},
            )

    st.subheader("Resumo dos quatro indicadores")
    tabela_resumo = resumo.rename(index=ROTULOS)[
        ["anos", "vies_medio", "erro_abs_medio", "q_baixo", "q_alto", "pct_anos_acima"]
    ].rename(columns={"anos": "Anos", "vies_medio": "Viés médio", "erro_abs_medio": "Erro abs. médio",
                      "q_baixo": "Limite baixo", "q_alto": "Limite alto",
                      "pct_anos_acima": "% anos acima"})
    tabela_resumo.index.name = "Indicador"
    st.dataframe(tabela_resumo.style.format(precision=2, decimal=",", thousands=".")
                 .format("{:.0f}", subset=["Anos", "% anos acima"]),
                 width="stretch")
    st.caption("Câmbio em % (erro relativo); demais em pontos percentuais.")

# --------------------------------------------------------------------------- #
# Aba 2: premissas do ano-alvo
# --------------------------------------------------------------------------- #
with aba_premissas:
    if cenarios.empty or len(cenarios) < len(INDICADORES):
        st.warning(f"O Focus ainda não tem projeções para {ano_alvo} em todos os indicadores.")
    else:
        data_focus = pd.to_datetime(cenarios["data_focus"].max()).strftime("%d/%m/%Y")
        st.markdown(
            f"Ponto de partida: mediana do Focus de **{data_focus}** para {ano_alvo} "
            f"(traço laranja). A faixa aplica o erro histórico de {cobertura}% dos anos."
        )
        colunas = st.columns(4)
        for col, chave in zip(colunas, INDICADORES):
            with col:
                st.plotly_chart(
                    g.faixa_premissa(cenarios.loc[chave], ROTULOS[chave],
                                     INDICADORES[chave]["unidade"]),
                    width="stretch", config={"displayModeBar": False},
                )

        saida = cenarios[["focus_atual", "baixo", "central", "alto"]].copy()
        saida.insert(0, "unidade", [INDICADORES[k]["unidade"] for k in saida.index])
        saida.index.name = "Indicador"
        saida = saida.rename(index=ROTULOS, columns={
            "unidade": "Unidade", "focus_atual": "Focus atual", "baixo": "Baixo",
            "central": "Central", "alto": "Alto"})
        st.dataframe(saida.style.format(precision=2, decimal=",", thousands=".",
                                        subset=["Focus atual", "Baixo", "Central", "Alto"]),
                     width="stretch")
        st.download_button(
            "⬇️ Baixar premissas (CSV)",
            saida.to_csv(sep=";", decimal=",", encoding="utf-8-sig").encode("utf-8-sig"),
            file_name=f"premissas_orcamento_{ano_alvo}.csv", mime="text/csv",
        )
        st.caption(
            "Baixo/alto se referem ao valor do indicador, não a cenário bom ou ruim: "
            "PIB alto é bom para quase todo mundo; câmbio alto depende do seu negócio."
        )

# --------------------------------------------------------------------------- #
# Aba 3: DRE
# --------------------------------------------------------------------------- #
with aba_dre:
    if cenarios.empty or len(cenarios) < len(INDICADORES):
        st.warning("Faltam premissas para montar a DRE.")
    else:
        cambio_corrente = focus[focus["ano_ref"] == ano_alvo - 1]
        cambio_padrao = (
            float(cambio_corrente[cambio_corrente["indicador"] == "Câmbio"]
                  .sort_values("data")["mediana"].iloc[-1])
            if not cambio_corrente[cambio_corrente["indicador"] == "Câmbio"].empty else 5.5
        )

        with st.expander("🏢 Perfil da empresa (ajuste para o seu negócio)", expanded=False):
            a, b, c = st.columns(3)
            receita = a.number_input(f"Receita líquida {ano_alvo - 1} (R$ mi)", 1.0, 1e6, 100.0)
            elasticidade = a.number_input("Elasticidade do volume ao PIB", -5.0, 10.0, 1.5, 0.1)
            repasse = a.slider("Repasse do IPCA ao preço", 0.0, 1.5, 0.9, 0.05)
            custo_pct = b.slider("Custo variável / receita", 0.0, 0.95, 0.55, 0.01)
            parcela_usd = b.slider("Parcela do custo em dólar", 0.0, 1.0, 0.30, 0.05)
            cambio_base = b.number_input(f"Câmbio embutido no custo {ano_alvo - 1}", 0.5, 20.0,
                                         round(cambio_padrao, 2), 0.05)
            fixas = c.number_input("Despesas fixas (R$ mi)", 0.0, 1e6, 25.0)
            depreciacao = c.number_input("Depreciação e amortização (R$ mi)", 0.0, 1e6, 5.0)
            divida = c.number_input("Dívida líquida (R$ mi)", -1e6, 1e6, 60.0)
            spread = c.number_input("Spread sobre a Selic (p.p.)", -5.0, 20.0, 2.0, 0.1)

        empresa = Empresa(
            receita_base=receita * 1e6, elasticidade_pib=elasticidade, repasse_ipca=repasse,
            custo_variavel_pct=custo_pct, parcela_custo_dolar=parcela_usd,
            despesas_fixas=fixas * 1e6, depreciacao=depreciacao * 1e6,
            divida_liquida=divida * 1e6, spread_divida=spread, cambio_base=cambio_base,
        )
        tabela, escolhas = dre_cenarios(empresa, cenarios)
        sens = sensibilidade(empresa, cenarios)

        lair = tabela.loc["Resultado antes do IR"]
        m1, m2, m3 = st.columns(3)
        m1.metric("Resultado antes do IR (central)", f"R$ {g.fmt_num(lair['Central'] / 1e6)} mi")
        m2.metric("No estresse", f"R$ {g.fmt_num(lair['Estresse'] / 1e6)} mi",
                  f"{g.fmt_num((lair['Estresse'] - lair['Central']) / 1e6)} mi")
        m3.metric("No cenário favorável", f"R$ {g.fmt_num(lair['Favorável'] / 1e6)} mi",
                  f"{g.fmt_num((lair['Favorável'] - lair['Central']) / 1e6)} mi")

        esquerda, direita = st.columns([1.1, 1])
        with esquerda:
            dre_mi = tabela / 1e6
            margens = pd.DataFrame(
                {col: [tabela.loc["EBITDA", col] / tabela.loc["Receita líquida", col] * 100]
                 for col in tabela.columns}, index=["Margem EBITDA (%)"])
            st.markdown(f"**DRE projetada {ano_alvo} (R$ milhões)**")
            st.dataframe(pd.concat([dre_mi, margens]).style.format(precision=1, decimal=",",
                                                                    thousands="."),
                         width="stretch")
            lados = pd.DataFrame(escolhas).rename(index=ROTULOS).replace(
                {"baixo": "limite baixo", "alto": "limite alto"})
            st.caption("Premissas usadas em cada cenário: " + "; ".join(
                f"{ind} → estresse no {lados.loc[ind, 'Estresse']}" for ind in lados.index) + ".")
        with direita:
            st.plotly_chart(g.tornado(sens, ROTULOS), width="stretch")
            maior = sens.iloc[-1]
            st.info(
                f"Para este perfil, a premissa que mais pesa é **{ROTULOS[maior['indicador']]}**: "
                f"oscila R$ {g.fmt_num(maior['amplitude'] / 1e6)} mi no resultado dentro da faixa "
                f"histórica. É nela que vale gastar tempo de análise e de hedge."
            )
        st.caption(
            "Modelo didático de drivers: volume ligado ao PIB, preço e despesas ao IPCA, parte do "
            "custo ao dólar e dívida à Selic. O estresse combina todas as premissas no lado "
            "desfavorável ao mesmo tempo, o que é conservador."
        )

# --------------------------------------------------------------------------- #
# Aba 4: metodologia
# --------------------------------------------------------------------------- #
with aba_metodo:
    st.markdown(
        """
### Como funciona

1. **Premissa histórica.** Para cada ano *Y*, pega a mediana do último Boletim Focus publicado
   até o fim do mês de corte (padrão: novembro de *Y-1*, quando a maioria das empresas fecha o
   orçamento). Fonte: recurso `ExpectativasMercadoAnuais` da API Olinda, com `baseCalculo = 0`,
   isto é, a mediana das projeções enviadas nos últimos 30 dias. Para câmbio e Selic, usa a
   variante "fim do ano". Registros antigos sem `baseCalculo` são tratados como base 0.
2. **Realizado.** Valor efetivo do ano *Y* no SGS do Banco Central:
   - IPCA: variação acumulada de janeiro a dezembro (série 433);
   - Selic: meta definida pelo Copom no último dia do ano (série 432);
   - Câmbio: PTAX de venda no último dia útil do ano (série 1);
   - PIB: variação real anual (série 7326).

   As definições seguem o FAQ do Focus (fim de período para câmbio e Selic; variação anual para
   IPCA e PIB).
3. **Erro.** `realizado − premissa` em pontos percentuais (câmbio: erro relativo em %).
4. **Faixa.** Percentis do erro histórico (ex.: 10 e 90 para 80% de cobertura) somados à mediana
   atual do Focus para o ano-alvo.
5. **DRE.** Um modelo simples de drivers mostra quanto cada premissa move o resultado e monta
   um teste de estresse.

### Limitações
- Amostra pequena (cerca de 20 anos); crises como 2002, 2015 e 2020 pesam muito na faixa.
- O PIB realizado é revisado pelo IBGE; usamos o dado mais recente, não o da época.
- O erro passado não garante o erro futuro. A faixa é um ponto de partida para discussão, não
  uma previsão.
"""
    )
