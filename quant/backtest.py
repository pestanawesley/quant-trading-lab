"""
Motor de backtest vetorizado, simples e honesto.

Modelo: estrategia long/flat (ou long/short) baseada em SINAL de posicao.
A IA gera as regras; AQUI elas viram numeros sobre dados reais.

Premissas explicitas (e conservadoras):
- O sinal de hoje vira posicao a partir do PROXIMO periodo (sem look-ahead).
- Custo de transacao cobrado a cada mudanca de posicao (slippage + corretagem).
- Sem alavancagem por padrao (posicao em [-1, 1]).

Isso NAO modela: liquidez, gaps de execucao, margem, dividendos separados do
preco ajustado. E um backtest de pesquisa, nao um simulador de corretora.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import metrics


@dataclass
class BacktestResult:
    returns: pd.Series          # retorno da ESTRATEGIA por periodo (liquido de custo)
    positions: pd.Series        # posicao mantida em cada periodo
    trade_returns: pd.Series    # retorno por trade fechado (para win rate / profit factor)
    timeframe: str
    initial: float

    def stats(self, risk_free: float = 0.0) -> dict:
        s = metrics.summary(self.returns, self.timeframe, risk_free, self.initial)
        s["win_rate"] = metrics.win_rate(self.trade_returns)
        s["profit_factor"] = metrics.profit_factor(self.trade_returns)
        s["n_trades"] = int(self.trade_returns.dropna().shape[0])
        return s


def run(prices: pd.DataFrame, signal: pd.Series, timeframe: str = "1d",
        initial: float = 10_000.0, cost_bps: float = 5.0) -> BacktestResult:
    """
    prices : DataFrame com coluna 'Close'.
    signal : Series de posicao desejada (-1 short, 0 fora, 1 comprado), mesmo indice.
    cost_bps : custo por troca de posicao, em basis points (5 = 0.05%).
    """
    close = prices["Close"]
    asset_ret = close.pct_change().fillna(0.0)

    # Posicao de hoje so atua amanha -> shift(1). Sem isso o backtest "ve o futuro".
    pos = signal.reindex(close.index).ffill().fillna(0.0).clip(-1, 1)
    pos_eff = pos.shift(1).fillna(0.0)

    # Custo proporcional ao tamanho da mudanca de posicao.
    turnover = pos_eff.diff().abs().fillna(pos_eff.abs())
    cost = turnover * (cost_bps / 10_000.0)

    strat_ret = pos_eff * asset_ret - cost

    # Retorno por trade: agrupa periodos enquanto a posicao nao muda.
    trade_returns = _trade_returns(pos_eff, asset_ret, cost)

    return BacktestResult(
        returns=strat_ret,
        positions=pos_eff,
        trade_returns=trade_returns,
        timeframe=timeframe,
        initial=initial,
    )


def _trade_returns(pos_eff: pd.Series, asset_ret: pd.Series, cost: pd.Series) -> pd.Series:
    """Compoe o retorno liquido dentro de cada bloco de posicao constante != 0."""
    block_id = (pos_eff != pos_eff.shift(1)).cumsum()
    per_period = pos_eff * asset_ret - cost
    out = {}
    for bid, idx in per_period.groupby(block_id).groups.items():
        if pos_eff.loc[idx].iloc[0] == 0:
            continue  # bloco "fora do mercado" nao e trade
        out[per_period.loc[idx].index[-1]] = (1.0 + per_period.loc[idx]).prod() - 1.0
    return pd.Series(out, dtype=float).sort_index()


# Geradores de sinal vivem em quant/strategies.py (catalogo unico). Re-exportados
# aqui por conveniencia/retrocompat.
from .strategies import sma_crossover, rsi_mean_reversion  # noqa: E402,F401
