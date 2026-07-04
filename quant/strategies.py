"""
Catalogo de estrategias — fonte unica da verdade.

Cada estrategia e uma funcao (prices: DataFrame, **params) -> Series de posicao
desejada (-1 short, 0 fora, 1 comprado), no indice dos precos. A IA desenha a
LOGICA (prompts 1/5/11 de PROMPTS.md); aqui ela vira sinal testavel.

Cada estrategia declara seus parametros com `grid` (valores candidatos), que
alimenta tanto o painel quanto o otimizador walk-forward (quant/optimize.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd


@dataclass
class Param:
    default: float
    grid: list = field(default_factory=list)   # valores candidatos p/ otimizacao
    kind: str = "int"                            # "int" | "float"


@dataclass
class Strategy:
    name: str
    label: str
    fn: Callable[..., pd.Series]
    params: dict
    family: str  # "tendencia" | "reversao" | "momentum" | "breakout"

    def defaults(self) -> dict:
        return {k: v.default for k, v in self.params.items()}


# --------------------------------------------------------------------------- #
# Indicadores auxiliares                                                       #
# --------------------------------------------------------------------------- #

def _rsi(close: pd.Series, period: int) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - 100 / (1 + rs)


def _atr(prices: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average True Range — base de stops e sizing por volatilidade."""
    h, l, c = prices["High"], prices["Low"], prices["Close"]
    prev = c.shift(1)
    tr = pd.concat([h - l, (h - prev).abs(), (l - prev).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


# --------------------------------------------------------------------------- #
# Geradores de sinal                                                          #
# --------------------------------------------------------------------------- #

def sma_crossover(prices, fast=50, slow=200):
    c = prices["Close"]
    return (c.rolling(int(fast)).mean() > c.rolling(int(slow)).mean()).astype(float)


def ema_crossover(prices, fast=20, slow=100):
    c = prices["Close"]
    f = c.ewm(span=int(fast), adjust=False).mean()
    s = c.ewm(span=int(slow), adjust=False).mean()
    return (f > s).astype(float)


def rsi_mean_reversion(prices, period=14, oversold=30, overbought=70):
    rsi = _rsi(prices["Close"], int(period))
    sig = pd.Series(np.nan, index=prices.index)
    sig[rsi < oversold] = 1.0
    sig[rsi > overbought] = 0.0
    return sig.ffill().fillna(0.0)


def macd(prices, fast=12, slow=26, signal=9):
    c = prices["Close"]
    line = c.ewm(span=int(fast), adjust=False).mean() - c.ewm(span=int(slow), adjust=False).mean()
    sig_line = line.ewm(span=int(signal), adjust=False).mean()
    return (line > sig_line).astype(float)


def bollinger_reversion(prices, period=20, n_std=2.0):
    """Compra quando o preco perfura a banda inferior; sai ao voltar a media."""
    c = prices["Close"]
    ma = c.rolling(int(period)).mean()
    sd = c.rolling(int(period)).std()
    lower = ma - float(n_std) * sd
    sig = pd.Series(np.nan, index=prices.index)
    sig[c < lower] = 1.0
    sig[c >= ma] = 0.0
    return sig.ffill().fillna(0.0)


def donchian_breakout(prices, period=20):
    """Comprado ao romper a maxima de N periodos; sai ao perder a minima de N."""
    c = prices["Close"]
    hi = c.rolling(int(period)).max()
    lo = c.rolling(int(period)).min()
    sig = pd.Series(np.nan, index=prices.index)
    sig[c >= hi.shift(1)] = 1.0
    sig[c <= lo.shift(1)] = 0.0
    return sig.ffill().fillna(0.0)


def momentum(prices, lookback=126):
    """Comprado se o retorno dos ultimos N periodos for positivo (time-series momentum)."""
    c = prices["Close"]
    return (c.pct_change(int(lookback)) > 0).astype(float)


def just_reversao(prices, ref=3, banda=1.8):
    """
    Adaptacao DIARIA dos principios PUBLICOS do metodo JUST (Paulinho Lima):
    contratendencia + reversao a media. Calcula um "preco justo" (media curta) e
    so opera quando o preco se DISTORCE muito dele (sai da banda), apostando na volta
    — evitando overtrading. Compra a distorcao pra baixo, vende a distorcao pra cima.

    ATENCAO: o metodo oficial e INTRADAY no mini-indice e proprietario/pago. Isto e a
    logica publica adaptada para analise de fechamento diario, NAO o robo JUST oficial.
    """
    c = prices["Close"]
    justo = c.rolling(int(ref)).mean()              # "preco justo" (referencia)
    desvio = c.rolling(int(ref) * 5).std()          # dispersao recente
    sup = justo + float(banda) * desvio
    inf = justo - float(banda) * desvio
    sig = pd.Series(np.nan, index=c.index)
    sig[c < inf] = 1.0                              # distorceu pra baixo -> compra
    sig[c > sup] = -1.0                             # distorceu pra cima -> vende
    sig[(c >= justo) & (c <= sup)] = 0.0            # voltou ao redor do justo -> zera
    return sig.ffill().fillna(0.0)


# --------------------------------------------------------------------------- #
# Registry                                                                    #
# --------------------------------------------------------------------------- #

REGISTRY: dict[str, Strategy] = {
    "sma_crossover": Strategy(
        "sma_crossover", "Cruzamento de Medias (SMA)", sma_crossover, family="tendencia",
        params={"fast": Param(50, [10, 20, 30, 50], "int"),
                "slow": Param(200, [100, 150, 200, 250], "int")},
    ),
    "ema_crossover": Strategy(
        "ema_crossover", "Cruzamento de Medias (EMA)", ema_crossover, family="tendencia",
        params={"fast": Param(20, [8, 12, 20, 34], "int"),
                "slow": Param(100, [50, 100, 150, 200], "int")},
    ),
    "rsi_mean_reversion": Strategy(
        "rsi_mean_reversion", "Reversao a Media (RSI)", rsi_mean_reversion, family="reversao",
        params={"period": Param(14, [7, 14, 21], "int"),
                "oversold": Param(30, [20, 25, 30, 35], "int"),
                "overbought": Param(70, [65, 70, 75, 80], "int")},
    ),
    "macd": Strategy(
        "macd", "MACD (momentum)", macd, family="momentum",
        params={"fast": Param(12, [8, 12, 16], "int"),
                "slow": Param(26, [21, 26, 34], "int"),
                "signal": Param(9, [7, 9, 12], "int")},
    ),
    "bollinger_reversion": Strategy(
        "bollinger_reversion", "Bandas de Bollinger (reversao)", bollinger_reversion, family="reversao",
        params={"period": Param(20, [14, 20, 30], "int"),
                "n_std": Param(2.0, [1.5, 2.0, 2.5], "float")},
    ),
    "donchian_breakout": Strategy(
        "donchian_breakout", "Rompimento Donchian (breakout)", donchian_breakout, family="breakout",
        params={"period": Param(20, [10, 20, 40, 55], "int")},
    ),
    "momentum": Strategy(
        "momentum", "Momentum (time-series)", momentum, family="momentum",
        params={"lookback": Param(126, [63, 126, 189, 252], "int")},
    ),
    "just_reversao": Strategy(
        "just_reversao", "Reversão JUST — adaptado (Paulinho Lima)", just_reversao, family="reversao",
        params={"ref": Param(3, [2, 3, 5, 8], "int"),
                "banda": Param(1.8, [1.2, 1.5, 1.8, 2.2], "float")},
    ),
}


def get(name: str) -> Strategy:
    if name not in REGISTRY:
        raise KeyError(f"estrategia '{name}' nao existe. Opcoes: {list(REGISTRY)}")
    return REGISTRY[name]
