"""Simula as respostas das APIs do Banco Central para os testes (sem rede).

Os números são sintéticos: servem para testar o pipeline, não para análise.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from urllib.parse import parse_qs, unquote, urlparse

import numpy as np

ANOS = range(1999, 2032)
_rng = np.random.default_rng(42)

# "Realizado" sintético por ano.
REAL = {
    "IPCA": {a: 4.5 + 2.5 * np.sin(a / 2.3) for a in ANOS},
    "Selic": {a: 11 + 4 * np.cos(a / 3.1) for a in ANOS},
    "Câmbio": {a: 2.0 + 0.15 * (a - 1999) + 0.3 * np.sin(a) for a in ANOS},
    "PIB": {a: 2.0 + 2.5 * np.sin(a / 1.7) for a in ANOS},
}
# Viés sistemático do "mercado" (o realizado vem acima do esperado no IPCA, por ex.).
VIES = {"IPCA": -0.6, "Selic": -0.3, "Câmbio": -0.25, "PIB": 0.4}
NOMES = {
    "IPCA": "IPCA",
    "Selic": "Selic",
    "Meta para taxa over-selic": "Selic",
    "Câmbio": "Câmbio",
    "Taxa de câmbio": "Câmbio",
    "PIB Total": "PIB",
}
SGS = {433: "IPCA", 432: "Selic", 1: "Câmbio", 7326: "PIB"}
_RUIDO = {(k, a): _rng.normal(0, 0.8) for k in REAL for a in ANOS}


def _sextas(ano: int):
    d = date(ano, 1, 1)
    while d.weekday() != 4:
        d += timedelta(days=1)
    while d.year == ano and d <= date(2026, 11, 13):
        yield d
        d += timedelta(days=7)


def _expectativa(chave: str, data: date, ano_ref: int) -> float:
    meses_ate_fim = (ano_ref - data.year) * 12 + (12 - data.month)
    peso = min(meses_ate_fim / 24, 1.0)  # converge para o realizado
    erro = (VIES[chave] + _RUIDO[(chave, ano_ref)]) * peso
    real = REAL[chave].get(ano_ref, REAL[chave][2026])
    return real * (1 + erro / 10) if chave == "Câmbio" else real + erro


def _focus(query: dict) -> dict:
    filtro = unquote(query["$filter"][0])
    nome = re.search(r"Indicador eq '([^']+)'", filtro).group(1)
    ano = int(re.search(r"Data ge '(\d{4})", filtro).group(1))
    chave = NOMES[nome]
    # Simula a troca de nome do câmbio/Selic na API em 2021.
    if nome in ("Taxa de câmbio", "Meta para taxa over-selic") and ano >= 2021:
        return {"value": []}
    if nome in ("Câmbio", "Selic") and ano < 2021:
        return {"value": []}
    if int(query.get("$skip", ["0"])[0]) > 0:
        return {"value": []}

    linhas = []
    for d in _sextas(ano):
        for ano_ref in range(ano, ano + 5):
            valor = _expectativa(chave, d, ano_ref)
            detalhes = [None]
            if chave == "Câmbio" and ano < 2021:
                detalhes = ["Fim do ano", "Média do ano"]
            for det in detalhes:
                for base in (0, 1):
                    linhas.append(
                        {
                            "Indicador": nome,
                            "IndicadorDetalhe": det,
                            "Data": d.isoformat(),
                            "DataReferencia": str(ano_ref),
                            # A variante "média" e a base de 5 dias vêm deslocadas
                            # para o teste detectar se o filtro falhar.
                            "Mediana": round(valor + (50 if det == "Média do ano" else 0)
                                             + (0.01 if base == 1 else 0), 4),
                            "baseCalculo": base,
                        }
                    )
    return {"value": linhas}


def _sgs(codigo: int, query: dict) -> list:
    ini = date(*reversed([int(x) for x in query["dataInicial"][0].split("/")]))
    fim = date(*reversed([int(x) for x in query["dataFinal"][0].split("/")]))
    assert (fim - ini).days <= 3653, "consulta SGS acima de 10 anos"
    chave = SGS[codigo]
    saida = []
    for ano in range(ini.year, fim.year + 1):
        real = REAL[chave][ano]
        if chave == "IPCA":
            mensal = ((1 + real / 100) ** (1 / 12) - 1) * 100
            for mes in range(1, 13):
                d = date(ano, mes, 1)
                if ini <= d <= fim and d <= date(2026, 10, 1):
                    saida.append({"data": d.strftime("%d/%m/%Y"), "valor": f"{mensal:.6f}"})
        elif chave == "PIB":
            if ano <= 2025:
                saida.append({"data": f"01/01/{ano}", "valor": f"{real:.2f}"})
        else:
            # Diária: só alguns pontos, o último no fim do ano carrega o valor "realizado".
            for d in (date(ano, 6, 30), date(ano, 12, 30)):
                if ini <= d <= fim and d <= date(2026, 11, 13):
                    v = real if d.month == 12 else real * 0.9
                    saida.append({"data": d.strftime("%d/%m/%Y"), "valor": f"{v:.4f}"})
    return saida


def get_falso(url: str):
    partes = urlparse(url)
    query = parse_qs(partes.query, keep_blank_values=True)
    if "olinda" in partes.netloc:
        return _focus(query)
    codigo = int(re.search(r"bcdata\.sgs\.(\d+)", partes.path).group(1))
    return _sgs(codigo, query)
