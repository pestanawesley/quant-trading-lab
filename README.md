# Quant Trading Lab

A quantitative trading research toolkit with a deterministic Python core and a single‑screen
web cockpit. The design rule is strict: **the AI proposes strategies and reads the market; the
code computes every number.** No performance metric (Sharpe, CAGR, drawdown, win rate, Monte
Carlo) is ever estimated — all of it comes from the `quant/` engine running over **real**
historical data (Yahoo Finance). A number without code behind it is a hallucination, and here
the subject is money.

> Research tool, not a brokerage simulator, and not investment advice. Backtests don't predict
> the future.

## Core engine (`quant/`)

| Module | Responsibility |
|---|---|
| `data.py` | Downloads real OHLCV (yfinance) + local parquet cache |
| `metrics.py` | CAGR, Sharpe, Sortino, max drawdown, win rate, profit factor |
| `strategies.py` | Strategy **registry** + indicators (RSI, ATR, …) |
| `backtest.py` | Vectorized backtest engine (no look‑ahead bias) |
| `montecarlo.py` | Robustness via bootstrap resampling of real returns |
| `optimize.py` | Grid search + **walk‑forward** (out‑of‑sample, anti‑overfitting) |
| `portfolio.py` | Multi‑asset allocation, correlation, max‑Sharpe |
| `regime.py` | Trend / volatility / volume regime detection |
| `sizing.py` | Risk‑based position sizing + trade setups (ATR) |
| `factor.py` | Cross‑sectional multi‑factor ranking |
| `macro.py` | Macro environment (rates, VIX, USD) → risk‑on / risk‑off |

Adding a strategy = one function `(prices, **params) -> position Series (-1/0/1)` plus a
registry entry — the panel and the optimizer pick it up automatically; no need to touch the server.

## Web cockpit (`app/`)

A Flask single‑screen cockpit (Chart.js): live watchlist, best movers, headlines, an economic
calendar, and a paper‑trading module with a 3:1 risk plan — click any asset for a
traffic‑light read (how it stands / what to do / entry‑stop‑target), all in plain language.

## Strategies implemented

Trend: `sma_crossover`, `ema_crossover` · Mean reversion: `rsi_mean_reversion`,
`bollinger_reversion` · Momentum: `macd`, `momentum` · Breakout: `donchian_breakout`.

## Run it

```bash
pip install -r requirements.txt          # pandas, numpy, yfinance, scipy, flask, pyarrow
python app/server.py                      # cockpit on http://127.0.0.1:5056
python examples/demo_backtest.py AAPL     # end‑to‑end terminal demo (or PETR4.SA, BTC-USD)
```

Tickers: B3 uses the `.SA` suffix (`PETR4.SA`), crypto uses `-USD` (`BTC-USD`), US equities plain (`AAPL`).

## A note on security

Live‑trading is a separate, **off‑by‑default** adapter (`quant/broker.py`) with three
independent safety locks. API keys are never stored in code or in the repo — they are read at
runtime from a git‑ignored `secrets.env` (see `secrets.env.example` for the template).

## Stack

Python 3.11 · pandas · numpy · yfinance · scipy · Flask · Chart.js.
