"""Coleta de dados públicos do Banco Central.

Uso:
    python -m src.coleta            # atualização incremental
    python -m src.coleta --completo # baixa todo o histórico de novo

Gera em data/:
    focus.csv       -> mediana das expectativas anuais (indicador, data, ano_ref, mediana)
    realizados.csv  -> valor realizado por ano (indicador, ano, realizado)
    metadados.json  -> data da última atualização
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import date, datetime
from typing import Callable
from urllib.parse import quote

import numpy as np
import pandas as pd
import requests

from .config import (
    ANO_INICIO,
    ARQ_FOCUS,
    ARQ_METADADOS,
    ARQ_REALIZADOS,
    INDICADORES,
    PASTA_DADOS,
)

URL_FOCUS = (
    "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
    "ExpectativasMercadoAnuais"
)
URL_SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
TOP_ODATA = 10_000
SEGURO_URL = "',()"

GetJson = Callable[[str], object]


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
def get_json(url: str, tentativas: int = 4, espera: float = 2.0) -> object:
    """GET com novas tentativas e espera exponencial (as APIs do BC oscilam)."""
    ultimo_erro: Exception | None = None
    for i in range(tentativas):
        try:
            resp = requests.get(
                url,
                timeout=90,
                headers={"Accept": "application/json", "User-Agent": "premissas-orcamento/1.0"},
            )
            resp.raise_for_status()
            return resp.json()
        except (requests.RequestException, ValueError) as erro:
            ultimo_erro = erro
            if i < tentativas - 1:
                time.sleep(espera * 2**i)
    raise RuntimeError(f"Falha ao acessar {url}: {ultimo_erro}")


def montar_url_odata(params: dict) -> str:
    partes = [f"{chave}={quote(str(valor), safe=SEGURO_URL)}" for chave, valor in params.items()]
    return f"{URL_FOCUS}?{'&'.join(partes)}"


# --------------------------------------------------------------------------- #
# Focus
# --------------------------------------------------------------------------- #
def baixar_focus_bruto(
    nome_focus: str, ano_ini: int, ano_fim: int, get: GetJson = get_json
) -> pd.DataFrame:
    """Baixa as expectativas anuais de um indicador, um ano de relatórios por vez.

    Paginar por ano (em vez de só usar $skip) mantém cada resposta pequena e
    evita perder linhas por ordenação instável.
    """
    linhas: list[dict] = []
    for ano in range(ano_ini, ano_fim + 1):
        filtro = (
            f"Indicador eq '{nome_focus}' and Data ge '{ano}-01-01' and Data le '{ano}-12-31'"
        )
        pular = 0
        while True:
            params = {
                "$format": "json",
                "$filter": filtro,
                "$select": "Indicador,IndicadorDetalhe,Data,DataReferencia,Mediana,baseCalculo",
                "$orderby": "Data",
                "$top": TOP_ODATA,
                "$skip": pular,
            }
            resposta = get(montar_url_odata(params))
            valores = resposta.get("value", []) if isinstance(resposta, dict) else []
            linhas.extend(valores)
            if len(valores) < TOP_ODATA:
                break
            pular += TOP_ODATA
    return pd.DataFrame(linhas)


def tratar_focus(bruto: pd.DataFrame, chave: str) -> pd.DataFrame:
    """Padroniza colunas e deixa uma mediana por (data do relatório, ano de referência)."""
    colunas = ["indicador", "data", "ano_ref", "mediana"]
    if bruto.empty:
        return pd.DataFrame(columns=colunas)

    df = bruto.rename(
        columns={
            "Data": "data",
            "DataReferencia": "ano_ref",
            "Mediana": "mediana",
            "baseCalculo": "base_calculo",
            "IndicadorDetalhe": "detalhe",
        }
    ).copy()
    df["indicador"] = chave
    df["data"] = pd.to_datetime(df["data"], errors="coerce")
    df["ano_ref"] = pd.to_numeric(df["ano_ref"], errors="coerce")
    df["mediana"] = pd.to_numeric(df["mediana"], errors="coerce")
    df = df.dropna(subset=["data", "ano_ref", "mediana"])

    # Câmbio e Selic já tiveram as variantes "Fim do ano" e "Média do ano":
    # fica só a de fim de ano (ou a linha sem detalhe).
    if "detalhe" in df.columns:
        detalhe = df["detalhe"].fillna("").astype(str).str.lower()
        df = df[(detalhe == "") | detalhe.str.contains("fim")]

    # baseCalculo 0 = projeções dos últimos 30 dias (a mediana que sai no relatório Focus).
    if "base_calculo" in df.columns:
        df["base_calculo"] = pd.to_numeric(df["base_calculo"], errors="coerce").fillna(0)
        df = df.sort_values("base_calculo")
    df = df.drop_duplicates(["indicador", "data", "ano_ref"], keep="first")

    df["ano_ref"] = df["ano_ref"].astype(int)
    return df[colunas].sort_values(["data", "ano_ref"]).reset_index(drop=True)


def baixar_focus(chave: str, ano_ini: int, ano_fim: int, get: GetJson = get_json) -> pd.DataFrame:
    partes = [
        baixar_focus_bruto(nome, ano_ini, ano_fim, get=get)
        for nome in INDICADORES[chave]["nomes_focus"]
    ]
    partes = [p for p in partes if not p.empty]
    bruto = pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()
    return tratar_focus(bruto, chave)


# --------------------------------------------------------------------------- #
# SGS (realizados)
# --------------------------------------------------------------------------- #
def janelas_10_anos(inicio: date, fim: date) -> list[tuple[date, date]]:
    """A API do SGS limita cada consulta a no máximo 10 anos."""
    janelas = []
    ini = date(inicio.year, 1, 1)
    while ini <= fim:
        fim_janela = min(date(ini.year + 9, 12, 31), fim)
        janelas.append((ini, fim_janela))
        ini = date(fim_janela.year + 1, 1, 1)
    return janelas


def baixar_sgs(codigo: int, inicio: date, fim: date, get: GetJson = get_json) -> pd.DataFrame:
    partes = []
    for ini, fim_janela in janelas_10_anos(inicio, fim):
        url = (
            f"{URL_SGS.format(codigo=codigo)}?formato=json"
            f"&dataInicial={ini:%d/%m/%Y}&dataFinal={fim_janela:%d/%m/%Y}"
        )
        dados = get(url)
        if isinstance(dados, list) and dados:
            partes.append(pd.DataFrame(dados))
    if not partes:
        return pd.DataFrame(columns=["data", "valor"])
    df = pd.concat(partes, ignore_index=True)
    df["data"] = pd.to_datetime(df["data"], format="%d/%m/%Y")
    df["valor"] = pd.to_numeric(df["valor"], errors="coerce")
    return df.dropna().drop_duplicates("data").sort_values("data").reset_index(drop=True)


def anualizar(serie: pd.DataFrame, agregacao: str, ano_atual: int) -> pd.Series:
    """Converte a série do SGS no valor anual comparável ao Focus. Só anos fechados."""
    df = serie.copy()
    df["ano"] = df["data"].dt.year
    df = df[df["ano"] < ano_atual]
    if df.empty:
        return pd.Series(dtype=float, name="realizado")

    if agregacao == "acumulado_mensal":
        grupos = df.groupby("ano")["valor"]
        acumulado = grupos.apply(lambda s: (np.prod(1 + s / 100) - 1) * 100)
        resultado = acumulado[grupos.count() == 12]  # exige os 12 meses
    elif agregacao in ("ultimo", "anual"):
        resultado = df.sort_values("data").groupby("ano")["valor"].last()
    else:
        raise ValueError(f"Agregação desconhecida: {agregacao}")
    return resultado.rename("realizado")


def baixar_realizados(chave: str, hoje: date, get: GetJson = get_json) -> pd.DataFrame:
    cfg = INDICADORES[chave]
    serie = baixar_sgs(cfg["sgs"], date(ANO_INICIO - 1, 1, 1), hoje, get=get)
    anual = anualizar(serie, cfg["agregacao"], hoje.year).reset_index()
    anual.insert(0, "indicador", chave)
    return anual[["indicador", "ano", "realizado"]]


# --------------------------------------------------------------------------- #
# Orquestração
# --------------------------------------------------------------------------- #
def atualizar(completo: bool = False, get: GetJson = get_json, hoje: date | None = None) -> None:
    hoje = hoje or date.today()
    PASTA_DADOS.mkdir(parents=True, exist_ok=True)

    focus_antigo = pd.DataFrame()
    ano_ini_focus = ANO_INICIO
    if ARQ_FOCUS.exists() and not completo:
        focus_antigo = pd.read_csv(ARQ_FOCUS, parse_dates=["data"])
        if not focus_antigo.empty:
            # Rebaixa o último ano salvo inteiro, para pegar relatórios novos e revisões.
            ano_ini_focus = int(focus_antigo["data"].dt.year.max())
            focus_antigo = focus_antigo[focus_antigo["data"].dt.year < ano_ini_focus]

    focus_partes, realizados_partes = [focus_antigo], []
    for chave in INDICADORES:
        print(f"[{chave}] Focus {ano_ini_focus}-{hoje.year}...", flush=True)
        focus_partes.append(baixar_focus(chave, ano_ini_focus, hoje.year, get=get))
        print(f"[{chave}] realizados (SGS {INDICADORES[chave]['sgs']})...", flush=True)
        realizados_partes.append(baixar_realizados(chave, hoje, get=get))

    focus = (
        pd.concat([p for p in focus_partes if not p.empty], ignore_index=True)
        .drop_duplicates(["indicador", "data", "ano_ref"], keep="last")
        .sort_values(["indicador", "data", "ano_ref"])
    )
    realizados = pd.concat(realizados_partes, ignore_index=True)

    focus.to_csv(ARQ_FOCUS, index=False, date_format="%Y-%m-%d")
    realizados.to_csv(ARQ_REALIZADOS, index=False)
    ARQ_METADADOS.write_text(
        json.dumps(
            {
                "atualizado_em": datetime.now().isoformat(timespec="seconds"),
                "ultimo_relatorio_focus": focus["data"].max().strftime("%Y-%m-%d"),
                "linhas_focus": int(len(focus)),
                "linhas_realizados": int(len(realizados)),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"OK: {len(focus):,} linhas de Focus e {len(realizados)} realizados salvos em data/.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Baixa Focus e realizados do Banco Central.")
    parser.add_argument("--completo", action="store_true", help="baixa todo o histórico de novo")
    args = parser.parse_args()
    atualizar(completo=args.completo)


if __name__ == "__main__":
    main()
