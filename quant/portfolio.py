"""
Construcao e analise de portfolio multi-ativo (prompt 7 de PROMPTS.md).

Pesos vindos da IA/usuario; risco, retorno e correlacao vindos de dados reais.
Inclui um otimizador classico opcional (max Sharpe via amostragem de pesos), util
quando o usuario nao tem uma alocacao em mente.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import data, metrics


def _aligned_returns(tickers: list[str], start: str, interval: str = "1d") -> pd.DataFrame:
    """Matriz de retornos diarios alinhada (datas em comum) para todos os tickers."""
    cols = {}
    for t in tickers:
        px = data.load(t, start=start, interval=interval)
        cols[t] = px["Close"].pct_change()
    df = pd.DataFrame(cols).dropna()
    if df.empty:
        raise ValueError("Sem datas em comum entre os ativos (confira tickers/periodo).")
    return df


def analyze(tickers: list[str], weights: dict | None = None, start: str = "2018-01-01",
            risk_free: float = 0.10, rebalance: str = "ME") -> dict:
    """
    weights: dict ticker->peso (soma 1). Se None, usa equal-weight.
    rebalance: frequencia de rebalanceamento pandas ('ME'=mensal, 'QE'=trimestral, ''=nunca).
    """
    rets = _aligned_returns(tickers, start)
    tickers = list(rets.columns)

    if weights is None:
        w = pd.Series(1.0 / len(tickers), index=tickers)
    else:
        w = pd.Series(weights).reindex(tickers).fillna(0.0)
        if w.sum() == 0:
            raise ValueError("pesos somam zero")
        w = w / w.sum()

    port_ret = _portfolio_returns(rets, w, rebalance)

    s = metrics.summary(port_ret, "1d", risk_free)
    s["sharpe"] = metrics.sharpe_ratio(port_ret, "1d", risk_free)

    corr = rets.corr().round(3)
    contrib = (rets.std() * w).to_dict()  # contribuicao bruta de risco por ativo

    return {
        "tickers": tickers,
        "weights": {k: round(float(v), 4) for k, v in w.items()},
        "stats": s,
        "per_asset": {
            t: {
                "cagr": round(metrics.cagr(rets[t], "1d"), 4),
                "vol_anual": round(metrics.annualized_volatility(rets[t], "1d"), 4),
                "max_drawdown": round(metrics.max_drawdown(rets[t]), 4),
                "sharpe": round(metrics.sharpe_ratio(rets[t], "1d", risk_free), 3),
            } for t in tickers
        },
        "correlation": corr.to_dict(),
        "risk_contribution": {k: round(float(v), 5) for k, v in contrib.items()},
        "equity": _equity_payload(port_ret),
    }


def _portfolio_returns(rets: pd.DataFrame, w: pd.Series, rebalance: str) -> pd.Series:
    """Retorno da carteira com rebalanceamento periodico (drift entre datas)."""
    if not rebalance:
        return (rets * w).sum(axis=1)
    out = []
    for _, chunk in rets.groupby(rets.index.to_period(_period_alias(rebalance))):
        # dentro do periodo os pesos derivam com o preco; rebalanceia no inicio.
        growth = (1 + chunk).cumprod()
        val = (growth * w).sum(axis=1)
        out.append(val.pct_change().fillna((val.iloc[0] - 1)))
    return pd.concat(out)


def _period_alias(rb: str) -> str:
    return {"ME": "M", "QE": "Q", "YE": "Y"}.get(rb, "M")


def optimize_max_sharpe(tickers: list[str], start: str = "2018-01-01",
                        risk_free: float = 0.10, n_samples: int = 20_000,
                        seed: int = 42) -> dict:
    """Procura pesos de maior Sharpe por amostragem de Monte Carlo (long-only, soma 1)."""
    rets = _aligned_returns(tickers, start)
    tickers = list(rets.columns)
    mean = rets.mean().values * 252
    cov = rets.cov().values * 252
    rng = np.random.default_rng(seed)

    best = {"sharpe": -np.inf}
    for _ in range(n_samples):
        w = rng.random(len(tickers))
        w /= w.sum()
        ret = float(w @ mean)
        vol = float(np.sqrt(w @ cov @ w))
        sh = (ret - risk_free) / vol if vol > 0 else -np.inf
        if sh > best["sharpe"]:
            best = {"sharpe": round(sh, 3), "ret_anual": round(ret, 4),
                    "vol_anual": round(vol, 4),
                    "weights": {t: round(float(x), 4) for t, x in zip(tickers, w)}}
    return best


def _equity_payload(port_ret: pd.Series) -> dict:
    eq = metrics.equity_curve(port_ret, 10_000.0)
    dd = metrics.drawdown_series(port_ret)
    step = max(1, len(eq) // 600)
    return {
        "dates": [str(d.date()) for d in eq.index[::step]],
        "equity": [round(float(x), 2) for x in eq.values[::step]],
        "drawdown": [round(float(x) * 100, 2) for x in dd.values[::step]],
    }
