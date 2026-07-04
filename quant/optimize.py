"""
Otimizacao de parametros COM honestidade estatistica.

O pecado mortal do backtest e otimizar e reportar o resultado no MESMO periodo:
sempre se acha um Sharpe lindo que e puro overfitting e morre ao vivo. Aqui:

1. `grid_search`    -> melhor combo num periodo (in-sample). Util, mas otimista.
2. `walk_forward`   -> otimiza numa janela, MEDE na janela seguinte (out-of-sample),
                       anda pra frente e repete. O resultado out-of-sample e o que
                       chega perto da realidade. So confie nesse.

Prompt 6 de PROMPTS.md.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass

import pandas as pd

from . import backtest, metrics, strategies


def _combos(strategy: strategies.Strategy) -> list[dict]:
    keys = list(strategy.params)
    grids = [strategy.params[k].grid or [strategy.params[k].default] for k in keys]
    out = []
    for values in itertools.product(*grids):
        combo = dict(zip(keys, values))
        # SMA/EMA: descarta combinacoes invalidas (rapida >= lenta).
        if "fast" in combo and "slow" in combo and combo["fast"] >= combo["slow"]:
            continue
        out.append(combo)
    return out


def _score(prices: pd.DataFrame, strategy: strategies.Strategy, params: dict,
           cost_bps: float, risk_free: float, metric: str) -> float:
    signal = strategy.fn(prices, **params)
    res = backtest.run(prices, signal, "1d", 10_000.0, cost_bps)
    s = res.stats(risk_free)
    val = s.get(metric)
    return float(val) if val is not None and val == val else float("-inf")


def grid_search(prices: pd.DataFrame, strategy_name: str, metric: str = "sharpe",
                cost_bps: float = 5.0, risk_free: float = 0.10) -> dict:
    """Melhor combinacao no periodo inteiro. ATENCAO: in-sample, otimista."""
    strat = strategies.get(strategy_name)
    ranked = []
    for combo in _combos(strat):
        ranked.append((_score(prices, strat, combo, cost_bps, risk_free, metric), combo))
    ranked.sort(key=lambda x: x[0], reverse=True)
    best_score, best_params = ranked[0]
    return {
        "metric": metric,
        "best_params": best_params,
        "best_score": best_score,
        "tested": len(ranked),
        "ranking": [{"params": p, metric: round(sc, 3)} for sc, p in ranked[:10]],
    }


@dataclass
class WalkForwardResult:
    oos_returns: pd.Series       # retornos out-of-sample concatenados (o que vale)
    folds: list                  # detalhe por janela
    metric: str

    def stats(self, risk_free: float = 0.10) -> dict:
        s = metrics.summary(self.oos_returns, "1d", risk_free)
        s["sharpe"] = metrics.sharpe_ratio(self.oos_returns, "1d", risk_free)
        return s


def walk_forward(prices: pd.DataFrame, strategy_name: str, metric: str = "sharpe",
                 n_folds: int = 5, train_ratio: float = 0.7,
                 cost_bps: float = 5.0, risk_free: float = 0.10) -> WalkForwardResult:
    """
    Divide o historico em `n_folds` blocos sequenciais. Em cada um: otimiza nos
    primeiros `train_ratio` e aplica os parametros vencedores no restante (que a
    otimizacao NUNCA viu). Concatena os trechos out-of-sample.
    """
    strat = strategies.get(strategy_name)
    n = len(prices)
    fold_size = n // n_folds
    oos_parts, folds = [], []

    for i in range(n_folds):
        lo = i * fold_size
        hi = n if i == n_folds - 1 else (i + 1) * fold_size
        block = prices.iloc[lo:hi]
        if len(block) < 60:
            continue
        cut = int(len(block) * train_ratio)
        train, test = block.iloc[:cut], block.iloc[cut:]
        if len(test) < 20:
            continue

        # Otimiza no treino.
        best_sc, best_p = float("-inf"), strat.defaults()
        for combo in _combos(strat):
            sc = _score(train, strat, combo, cost_bps, risk_free, metric)
            if sc > best_sc:
                best_sc, best_p = sc, combo

        # Mede no teste (out-of-sample) com os params do treino.
        sig = strat.fn(test, **best_p)
        res = test_res = backtest.run(test, sig, "1d", 10_000.0, cost_bps)
        oos_parts.append(test_res.returns)
        folds.append({
            "fold": i + 1,
            "train": [str(train.index[0].date()), str(train.index[-1].date())],
            "test": [str(test.index[0].date()), str(test.index[-1].date())],
            "best_params": best_p,
            "in_sample": round(best_sc, 3),
            "out_of_sample": round(res.stats(risk_free).get(metric) or float("nan"), 3),
        })

    oos = pd.concat(oos_parts) if oos_parts else pd.Series(dtype=float)
    return WalkForwardResult(oos_returns=oos, folds=folds, metric=metric)
