from datetime import date

import pandas as pd
import pytest

from src import coleta
from src.analise import (
    ano_alvo_padrao,
    calcular_erros,
    montar_cenarios,
    premissa_atual,
    premissas_no_corte,
    resumir_erros,
)
from src.dre import Empresa, dre_cenarios, projetar, sensibilidade
from tests.api_falsa import get_falso

HOJE = date(2026, 11, 14)


@pytest.fixture(scope="module")
def dados(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("data")
    mp = pytest.MonkeyPatch()
    for nome in ("ARQ_FOCUS", "ARQ_REALIZADOS", "ARQ_METADADOS"):
        mp.setattr(coleta, nome, pasta / getattr(coleta, nome).name)
    mp.setattr(coleta, "PASTA_DADOS", pasta)
    coleta.atualizar(completo=True, get=get_falso, hoje=HOJE)
    focus = pd.read_csv(pasta / "focus.csv", parse_dates=["data"])
    realizados = pd.read_csv(pasta / "realizados.csv")
    mp.undo()
    return focus, realizados


# ---------------------------- coleta ---------------------------------------- #
def test_janelas_respeitam_limite_de_10_anos():
    janelas = coleta.janelas_10_anos(date(2000, 1, 1), date(2026, 11, 14))
    assert janelas[0] == (date(2000, 1, 1), date(2009, 12, 31))
    assert janelas[-1][1] == date(2026, 11, 14)
    assert all((fim - ini).days <= 3653 for ini, fim in janelas)


def test_focus_filtra_media_do_ano_e_base_5_dias(dados):
    focus, _ = dados
    # A API falsa soma +50 na variante "Média do ano": se o filtro falhar, aparece aqui.
    assert focus["mediana"].max() < 40
    assert not focus.duplicated(["indicador", "data", "ano_ref"]).any()


def test_focus_junta_nomes_antigos_e_novos(dados):
    focus, _ = dados
    selic = focus[focus["indicador"] == "Selic"]
    assert selic["data"].dt.year.min() <= 2002 and selic["data"].dt.year.max() == 2026


def test_realizados_so_anos_fechados(dados):
    _, realizados = dados
    assert realizados["ano"].max() == 2025
    assert set(realizados["indicador"]) == {"IPCA", "Selic", "Câmbio", "PIB"}


def test_ipca_acumula_meses():
    serie = pd.DataFrame(
        {"data": pd.date_range("2024-01-01", periods=12, freq="MS"), "valor": [1.0] * 12}
    )
    anual = coleta.anualizar(serie, "acumulado_mensal", 2026)
    assert anual.loc[2024] == pytest.approx((1.01**12 - 1) * 100)


def test_ipca_ano_incompleto_e_descartado():
    serie = pd.DataFrame(
        {"data": pd.date_range("2024-01-01", periods=11, freq="MS"), "valor": [1.0] * 11}
    )
    assert coleta.anualizar(serie, "acumulado_mensal", 2026).empty


# ---------------------------- análise --------------------------------------- #
def test_premissa_usa_relatorio_ate_fim_de_novembro_do_ano_anterior(dados):
    focus, _ = dados
    premissas = premissas_no_corte(focus, mes_corte=11, defasagem=1)
    linha = premissas[(premissas["indicador"] == "IPCA") & (premissas["ano"] == 2020)].iloc[0]
    assert linha["data_premissa"].year == 2019 and linha["data_premissa"].month == 11


def test_erro_positivo_quando_realizado_acima():
    premissas = pd.DataFrame({"indicador": ["IPCA", "Câmbio"], "ano": [2020, 2020],
                              "data_premissa": pd.to_datetime(["2019-11-29"] * 2),
                              "premissa": [3.5, 4.0]})
    realizados = pd.DataFrame({"indicador": ["IPCA", "Câmbio"], "ano": [2020, 2020],
                               "realizado": [4.5, 5.0]})
    erros = calcular_erros(premissas, realizados).set_index("indicador")
    assert erros.loc["IPCA", "erro"] == pytest.approx(1.0)  # p.p.
    assert erros.loc["Câmbio", "erro"] == pytest.approx(25.0)  # %


def test_cenarios_ordenados_e_ano_alvo(dados):
    focus, realizados = dados
    assert ano_alvo_padrao(focus) == 2027
    erros = calcular_erros(premissas_no_corte(focus), realizados)
    resumo = resumir_erros(erros, cobertura=0.8)
    cen = montar_cenarios(premissa_atual(focus, 2027), resumo, ajustar_vies=True)
    assert set(cen.index) == {"IPCA", "Selic", "Câmbio", "PIB"}
    assert (cen["baixo"] <= cen["central"]).all() and (cen["central"] <= cen["alto"]).all()


# ---------------------------- DRE ------------------------------------------- #
def test_dre_fecha():
    dre = projetar(Empresa(), ipca=4.0, selic=10.0, cambio=5.5, pib=2.0)
    assert dre["Margem de contribuição"] == pytest.approx(
        dre["Receita líquida"] + dre["Custo variável"])
    assert dre["Resultado antes do IR"] == pytest.approx(
        dre["EBIT"] + dre["Despesa financeira"])


def test_estresse_pior_que_favoravel(dados):
    focus, realizados = dados
    erros = calcular_erros(premissas_no_corte(focus), realizados)
    cen = montar_cenarios(premissa_atual(focus, 2027), resumir_erros(erros))
    tabela, escolhas = dre_cenarios(Empresa(), cen)
    lair = tabela.loc["Resultado antes do IR"]
    assert lair["Estresse"] <= lair["Central"] <= lair["Favorável"]
    assert escolhas["Estresse"]["Selic"] == "alto"  # dívida: Selic alta piora
    assert len(sensibilidade(Empresa(), cen)) == 4
