"""
quant — nucleo deterministico do projeto Projecao de Acoes.

Camadas:
  data       -> baixa dados REAIS de mercado (yfinance + cache)
  metrics    -> CAGR, Sharpe, Sortino, drawdown, win rate (nunca estimados pela IA)
  backtest   -> motor vetorizado + geradores de sinal de exemplo
  montecarlo -> robustez por reamostragem dos retornos reais

A IA gera ESTRATEGIAS e LEITURAS de mercado (ver PROMPTS.md). Os NUMEROS de
performance saem daqui, sobre dados historicos. Regra de ouro: IA nao chuta metrica.
"""
from . import (  # noqa: F401
    backtest, data, factor, macro, mentor, metrics, montecarlo, news, optimize,
    paper, portfolio, quotes, regime, sizing, strategies,
)

__all__ = [
    "data", "metrics", "backtest", "montecarlo",
    "strategies", "optimize", "portfolio", "regime",
    "sizing", "factor", "macro", "quotes", "news", "mentor", "paper",
]
