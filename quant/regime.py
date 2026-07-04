"""
Deteccao de regime de mercado (prompt 4 de PROMPTS.md) — quantitativo, nao "achismo".

Classifica o estado ATUAL de um ativo em tres eixos medidos sobre dados reais:
  - Tendencia : alta / baixa / lateral  (inclinacao da SMA200 + posicao do preco)
  - Volatilidade: baixa / normal / alta (vol realizada vs. seu proprio percentil historico)
  - Volume    : fraco / normal / forte  (volume recente vs. media de 3 meses)

A IA usa essa leitura para recomendar o TIPO de estrategia (tendencia vs reversao).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import data, strategies


def detect(ticker: str, start: str = "2018-01-01",
           interval: str = "1d", use_cache: bool = True) -> dict:
    px = data.load(ticker, start=start, interval=interval, use_cache=use_cache)
    close, vol = px["Close"], px["Volume"]
    ret = close.pct_change()

    # --- Tendencia ---
    sma200 = close.rolling(200).mean()
    sma50 = close.rolling(50).mean()
    slope = (sma200.iloc[-1] / sma200.iloc[-22] - 1.0) if len(sma200.dropna()) > 22 else 0.0
    price_vs_ma = close.iloc[-1] / sma200.iloc[-1] - 1.0 if sma200.iloc[-1] == sma200.iloc[-1] else 0.0
    if slope > 0.01 and price_vs_ma > 0:
        trend = "alta"
    elif slope < -0.01 and price_vs_ma < 0:
        trend = "baixa"
    else:
        trend = "lateral"

    # --- Volatilidade (vol realizada 21d anualizada vs. percentil dela mesma) ---
    rv = ret.rolling(21).std() * np.sqrt(252)
    rv_now = float(rv.iloc[-1])
    pct = float((rv.dropna() < rv_now).mean())
    vol_state = "alta" if pct > 0.75 else "baixa" if pct < 0.25 else "normal"

    # --- Volume ---
    vol_ratio = float(vol.iloc[-21:].mean() / vol.iloc[-63:].mean()) if vol.iloc[-63:].mean() else 1.0
    vol_vol = "forte" if vol_ratio > 1.2 else "fraco" if vol_ratio < 0.8 else "normal"

    rec = _recommend(trend, vol_state)

    _last = close.index[-1]
    asof = _last.strftime("%d/%m/%Y %H:%M") if (_last.hour or _last.minute) else _last.strftime("%d/%m/%Y")
    return {
        "ticker": ticker,
        "asof": asof,
        "price": round(float(close.iloc[-1]), 2),
        "trend": trend,
        "trend_slope_22d": round(float(slope) * 100, 2),
        "price_vs_sma200_pct": round(float(price_vs_ma) * 100, 2),
        "sma50_above_sma200": bool(sma50.iloc[-1] > sma200.iloc[-1]),
        "volatility": vol_state,
        "vol_anual_atual": round(rv_now * 100, 1),
        "vol_percentil": round(pct * 100, 0),
        "volume": vol_vol,
        "volume_ratio_21_63": round(vol_ratio, 2),
        "recommendation": rec,
    }


def _recommend(trend: str, vol_state: str) -> dict:
    """Mapeia regime -> familia de estrategia sugerida (ver quant/strategies.py)."""
    if trend in ("alta", "baixa"):
        fam, why = "tendencia/momentum", "mercado direcional favorece seguir tendencia"
        avoid = "reversao a media (apanha de tendencia forte)"
    else:
        fam, why = "reversao", "mercado lateral favorece comprar fundo/vender topo"
        avoid = "breakout (gera falsos rompimentos no range)"
    if vol_state == "alta":
        avoid += "; reduzir tamanho de posicao (vol alta = stops mais largos)"
    suggested = [s.name for s in strategies.REGISTRY.values() if s.family in fam]
    return {"familia": fam, "porque": why, "evitar": avoid, "estrategias": suggested}
