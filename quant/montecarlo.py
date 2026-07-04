"""
Simulacao de Monte Carlo sobre os retornos REAIS de um backtest.

Ideia: a sequencia historica e so UM caminho possivel. Reembaralhando/reamostrando
os retornos realizados, vemos a distribuicao de resultados que aquela "borda"
estatistica poderia gerar — e quao fragil ela e.

NAO inventa retornos: reamostra os que a estrategia de fato produziu.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def simulate(returns: pd.Series, n_paths: int = 5_000, horizon: int | None = None,
             initial: float = 10_000.0, method: str = "bootstrap",
             seed: int | None = 42) -> dict:
    """
    returns : retornos por periodo da estrategia (saida do backtest).
    method  : 'bootstrap' (reamostra com reposicao, preserva fat tails) ou
              'normal' (assume normalidade — otimista demais, use so p/ comparar).
    Retorna distribuicao de capital final + estatisticas de risco.
    """
    r = returns.dropna().values
    if r.size == 0:
        raise ValueError("Serie de retornos vazia — rode o backtest antes.")

    horizon = horizon or r.size
    rng = np.random.default_rng(seed)

    if method == "bootstrap":
        draws = rng.choice(r, size=(n_paths, horizon), replace=True)
    elif method == "normal":
        draws = rng.normal(r.mean(), r.std(ddof=1), size=(n_paths, horizon))
    else:
        raise ValueError("method deve ser 'bootstrap' ou 'normal'")

    equity = initial * np.cumprod(1.0 + draws, axis=1)
    finals = equity[:, -1]

    # Max drawdown por caminho (vetorizado).
    running_max = np.maximum.accumulate(equity, axis=1)
    dd = equity / running_max - 1.0
    max_dd = dd.min(axis=1)

    return {
        "n_paths": n_paths,
        "horizon": horizon,
        "capital_final_mediano": float(np.median(finals)),
        "capital_final_p05": float(np.percentile(finals, 5)),
        "capital_final_p95": float(np.percentile(finals, 95)),
        "prob_perda": float((finals < initial).mean()),
        "prob_ruina_50pct": float((finals < initial * 0.5).mean()),
        "max_drawdown_mediano": float(np.median(max_dd)),
        "max_drawdown_p95_pior": float(np.percentile(max_dd, 5)),  # cauda ruim
        "_finals": finals,  # para histograma, se quiser plotar
    }


def format_result(s: dict, initial: float = 10_000.0) -> str:
    pct = lambda x: f"{x*100:,.1f}%"
    return (
        f"Caminhos simulados   : {s['n_paths']:,} (horizonte {s['horizon']} periodos)\n"
        f"Capital final mediano: US$ {s['capital_final_mediano']:,.0f} (de US$ {initial:,.0f})\n"
        f"Faixa 90%            : US$ {s['capital_final_p05']:,.0f} .. US$ {s['capital_final_p95']:,.0f}\n"
        f"Prob. de terminar no prejuizo: {pct(s['prob_perda'])}\n"
        f"Prob. de perder metade do capital: {pct(s['prob_ruina_50pct'])}\n"
        f"Drawdown mediano     : {pct(s['max_drawdown_mediano'])}\n"
        f"Drawdown pior 5%     : {pct(s['max_drawdown_p95_pior'])}"
    )
