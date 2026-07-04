"""
Leitura de ambiente macro (prompt 11 de PROMPTS.md) — sinais de mercado, sem chute.

Em vez de "achar" o cenario, mede proxies negociados:
  ^TNX  -> juro de 10 anos dos EUA (x10; 42 = 4,2%). Direcao importa mais que nivel.
  ^VIX  -> "indice do medo": volatilidade implicada do S&P. Alto = risco/estresse.
  DX-Y.NYB -> dolar (DXY). Dolar forte aperta ativos de risco e emergentes.

Combina num veredito risk-on / neutro / risk-off, que a IA (ou as estrategias) usa
como FILTRO: em risk-off, reduzir exposicao / preferir defensivo.

Obs.: macro fundamental (inflacao, PIB) exige series do FRED/IBGE — fora do yfinance.
Aqui ficamos no que o mercado precifica em tempo real.
"""
from __future__ import annotations

import numpy as np

from . import data


def _trend_pct(series, lookback=21):
    if len(series) <= lookback:
        return 0.0
    return float(series.iloc[-1] / series.iloc[-lookback] - 1.0)


def snapshot(start: str = "2015-01-01") -> dict:
    out, score = {}, 0.0

    # --- Juros 10a EUA ---
    try:
        tnx = data.load("^TNX", start=start)["Close"]
        lvl = float(tnx.iloc[-1])   # ^TNX ja vem como a taxa em % (ex.: 4.45)
        chg = _trend_pct(tnx, 21) * 100
        rising = chg > 1.5
        out["juros_10a"] = {"nivel_pct": round(lvl, 2), "variacao_21d_pct": round(chg, 1),
                            "tendencia": "subindo" if rising else "caindo" if chg < -1.5 else "estavel"}
        score += -1 if rising else (1 if chg < -1.5 else 0)  # juro subindo pesa contra risco
    except Exception as e:
        out["juros_10a"] = {"erro": str(e)}

    # --- VIX ---
    try:
        vix = data.load("^VIX", start=start)["Close"]
        v = float(vix.iloc[-1])
        pct = float((vix.dropna() < v).mean())
        state = "estresse" if v > 25 else "calmo" if v < 15 else "normal"
        out["vix"] = {"valor": round(v, 1), "percentil_hist": round(pct * 100, 0), "estado": state}
        score += -2 if v > 25 else (1 if v < 15 else 0)
    except Exception as e:
        out["vix"] = {"erro": str(e)}

    # --- Dolar (DXY) ---
    try:
        dxy = data.load("DX-Y.NYB", start=start)["Close"]
        chg = _trend_pct(dxy, 21) * 100
        out["dolar_dxy"] = {"variacao_21d_pct": round(chg, 1),
                            "tendencia": "forte" if chg > 1 else "fraco" if chg < -1 else "lateral"}
        score += -1 if chg > 1 else (1 if chg < -1 else 0)  # dolar forte aperta risco
    except Exception as e:
        out["dolar_dxy"] = {"erro": str(e)}

    if score >= 2:
        verdict, action = "risk-on", "ambiente favoravel a ativos de risco; estrategias de tendencia/momentum tendem a funcionar melhor."
    elif score <= -2:
        verdict, action = "risk-off", "ambiente de estresse; reduzir exposicao, encurtar stops, preferir defensivo/caixa."
    else:
        verdict, action = "neutro", "sem vies macro claro; operar normal com gestao de risco padrao."

    out["score"] = score
    out["veredito"] = verdict
    out["recomendacao"] = action
    return out
