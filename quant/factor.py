"""
Modelo multifatorial cross-sectional (prompt 5 de PROMPTS.md).

Rankeia uma cesta de ativos combinando 4 fatores num score unico. Cada fator vira
z-score (padronizado entre os ativos), pondera-se e soma. Quem tem maior score e o
candidato "mais favorecido" pelos fatores HOJE.

Fatores (todos calculaveis com preco, sem depender de fundamentos pagos):
  momentum   : retorno 12-1 meses (classico; pula o ultimo mes p/ evitar reversao curta)
  tendencia  : preco vs. SMA200 (acima = saudavel)
  baixa_vol  : -volatilidade (premio de baixa volatilidade; menos vol pontua mais)
  valor*     : reversao de longo prazo — preco vs. media de 3 anos, invertido
               (*proxy tecnico de "barato"; valor fundamentalista exigiria balanco)

Pesos default iguais; o usuario/IA pode redistribuir.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import data

DEFAULT_WEIGHTS = {"momentum": 0.30, "tendencia": 0.25, "baixa_vol": 0.25, "valor": 0.20}


def _zscore(s: pd.Series) -> pd.Series:
    sd = s.std(ddof=0)
    return (s - s.mean()) / sd if sd > 0 else s * 0.0


def rank(tickers: list[str], start: str = "2018-01-01",
         weights: dict | None = None) -> dict:
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    tot = sum(w.values())
    w = {k: v / tot for k, v in w.items()}

    raw = {}
    closes = {}
    for t in tickers:
        try:
            px = data.load(t, start=start, interval="1d")
        except Exception:
            continue
        c = px["Close"]
        if len(c) < 260:
            continue
        closes[t] = c
        ret = c.pct_change()
        mom = c.iloc[-21] / c.iloc[-252] - 1.0            # 12-1 meses
        trend = c.iloc[-1] / c.rolling(200).mean().iloc[-1] - 1.0
        vol = ret.iloc[-252:].std() * np.sqrt(252)
        longma = c.rolling(min(756, len(c))).mean().iloc[-1]
        value = -(c.iloc[-1] / longma - 1.0)              # invertido: caro pontua menos
        raw[t] = {"momentum": mom, "tendencia": trend, "vol": vol, "valor": value}

    if len(raw) < 2:
        raise ValueError("Preciso de pelo menos 2 ativos com historico suficiente (>1 ano).")

    df = pd.DataFrame(raw).T
    z = pd.DataFrame(index=df.index)
    z["momentum"] = _zscore(df["momentum"])
    z["tendencia"] = _zscore(df["tendencia"])
    z["baixa_vol"] = _zscore(-df["vol"])     # menos vol -> z maior
    z["valor"] = _zscore(df["valor"])
    z["score"] = (z["momentum"] * w["momentum"] + z["tendencia"] * w["tendencia"]
                  + z["baixa_vol"] * w["baixa_vol"] + z["valor"] * w["valor"])
    z = z.sort_values("score", ascending=False)

    ranking = []
    for t in z.index:
        ranking.append({
            "ticker": t,
            "score": round(float(z.loc[t, "score"]), 3),
            "z": {f: round(float(z.loc[t, f]), 2)
                  for f in ["momentum", "tendencia", "baixa_vol", "valor"]},
            "raw": {"momentum_12_1": round(float(df.loc[t, "momentum"]) * 100, 1),
                    "trend_vs_sma200": round(float(df.loc[t, "tendencia"]) * 100, 1),
                    "vol_anual": round(float(df.loc[t, "vol"]) * 100, 1)},
        })

    # Carteira long dos melhores: top-metade, peso proporcional ao score positivo.
    pos = z[z["score"] > 0]["score"]
    longs = (pos / pos.sum()).to_dict() if not pos.empty else {}

    return {
        "weights": {k: round(v, 3) for k, v in w.items()},
        "ranking": ranking,
        "long_portfolio": {k: round(float(v), 3) for k, v in longs.items()},
        "asof": str(max(c.index[-1] for c in closes.values()).date()),
    }
