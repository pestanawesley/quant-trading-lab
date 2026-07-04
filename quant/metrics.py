"""
Metricas de performance — 100% deterministicas.

REGRA DE OURO DO PROJETO: nenhum numero de performance (Sharpe, CAGR, drawdown,
win rate) pode ser "estimado" por uma IA. Tudo aqui e calculado sobre a serie real
de retornos. Se nao ha dados, nao ha numero. Veja PROMPTS.md.

Convencao: `returns` e uma pandas.Series de retornos SIMPLES por periodo
(ex.: 0.01 = +1%), indexada por data.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Quantos periodos formam um ano, por timeframe. Usado para anualizar.
PERIODS_PER_YEAR = {
    "1d": 252,          # pregoes por ano
    "1h": 252 * 6.5,
    "1wk": 52,
    "1mo": 12,
}


def _ppy(timeframe: str) -> float:
    if timeframe not in PERIODS_PER_YEAR:
        raise ValueError(
            f"timeframe '{timeframe}' desconhecido. Use um de: {list(PERIODS_PER_YEAR)}"
        )
    return PERIODS_PER_YEAR[timeframe]


def equity_curve(returns: pd.Series, initial: float = 10_000.0) -> pd.Series:
    """Curva de capital a partir dos retornos compostos."""
    return initial * (1.0 + returns.fillna(0.0)).cumprod()


def total_return(returns: pd.Series) -> float:
    """Retorno acumulado no periodo inteiro (ex.: 0.5 = +50%)."""
    return float((1.0 + returns.fillna(0.0)).prod() - 1.0)


def cagr(returns: pd.Series, timeframe: str = "1d") -> float:
    """Taxa de crescimento anual composta."""
    n = returns.dropna().shape[0]
    if n == 0:
        return float("nan")
    growth = (1.0 + returns.fillna(0.0)).prod()
    if growth <= 0:
        return -1.0  # capital zerou
    years = n / _ppy(timeframe)
    return float(growth ** (1.0 / years) - 1.0)


def annualized_volatility(returns: pd.Series, timeframe: str = "1d") -> float:
    return float(returns.std(ddof=1) * np.sqrt(_ppy(timeframe)))


def sharpe_ratio(returns: pd.Series, timeframe: str = "1d", risk_free: float = 0.0) -> float:
    """
    Sharpe anualizado. `risk_free` e a taxa livre de risco ANUAL (ex.: 0.10 = 10% a.a.,
    use a Selic/T-bill conforme o mercado). Convertida para o periodo internamente.
    """
    ppy = _ppy(timeframe)
    rf_period = (1.0 + risk_free) ** (1.0 / ppy) - 1.0
    excess = returns.dropna() - rf_period
    sd = excess.std(ddof=1)
    if sd == 0 or np.isnan(sd):
        return float("nan")
    return float((excess.mean() / sd) * np.sqrt(ppy))


def sortino_ratio(returns: pd.Series, timeframe: str = "1d", risk_free: float = 0.0) -> float:
    """Como o Sharpe, mas penaliza so a volatilidade negativa (downside)."""
    ppy = _ppy(timeframe)
    rf_period = (1.0 + risk_free) ** (1.0 / ppy) - 1.0
    excess = returns.dropna() - rf_period
    downside = excess[excess < 0]
    dd = downside.std(ddof=1)
    if dd == 0 or np.isnan(dd):
        return float("nan")
    return float((excess.mean() / dd) * np.sqrt(ppy))


def drawdown_series(returns: pd.Series) -> pd.Series:
    """Serie de drawdown (sempre <= 0) a cada ponto da curva de capital."""
    eq = equity_curve(returns, initial=1.0)
    peak = eq.cummax()
    return eq / peak - 1.0


def max_drawdown(returns: pd.Series) -> float:
    """Maior queda do pico ao vale (ex.: -0.23 = -23%)."""
    dd = drawdown_series(returns)
    return float(dd.min()) if not dd.empty else float("nan")


def avg_recovery_periods(returns: pd.Series) -> float:
    """
    Tempo medio (em periodos) que a estrategia leva para voltar a um novo topo
    apos entrar em drawdown. Mede a dor de carregar a perda.
    """
    dd = drawdown_series(returns)
    in_dd = dd < 0
    if not in_dd.any():
        return 0.0
    lengths, run = [], 0
    for flag in in_dd:
        if flag:
            run += 1
        elif run > 0:
            lengths.append(run)
            run = 0
    if run > 0:  # drawdown ainda aberto no fim da serie
        lengths.append(run)
    return float(np.mean(lengths)) if lengths else 0.0


def win_rate(trade_returns: pd.Series) -> float:
    """Fracao de trades vencedores (use a serie de retorno POR TRADE, nao por periodo)."""
    t = trade_returns.dropna()
    if t.empty:
        return float("nan")
    return float((t > 0).mean())


def profit_factor(trade_returns: pd.Series) -> float:
    """Soma dos ganhos / soma das perdas (em modulo). > 1 e lucrativo."""
    t = trade_returns.dropna()
    gains = t[t > 0].sum()
    losses = -t[t < 0].sum()
    if losses == 0:
        return float("inf") if gains > 0 else float("nan")
    return float(gains / losses)


def summary(returns: pd.Series, timeframe: str = "1d", risk_free: float = 0.0,
            initial: float = 10_000.0) -> dict:
    """Painel completo de metricas a partir dos retornos por periodo."""
    return {
        "retorno_total": total_return(returns),
        "cagr": cagr(returns, timeframe),
        "vol_anual": annualized_volatility(returns, timeframe),
        "sharpe": sharpe_ratio(returns, timeframe, risk_free),
        "sortino": sortino_ratio(returns, timeframe, risk_free),
        "max_drawdown": max_drawdown(returns),
        "recuperacao_media_periodos": avg_recovery_periods(returns),
        "capital_final": float(equity_curve(returns, initial).iloc[-1]) if len(returns) else initial,
        "n_periodos": int(returns.dropna().shape[0]),
    }


def format_summary(s: dict) -> str:
    """Resumo legivel para terminal."""
    pct = lambda x: f"{x*100:,.2f}%" if x == x else "n/d"
    return (
        f"Retorno total : {pct(s['retorno_total'])}\n"
        f"CAGR          : {pct(s['cagr'])}\n"
        f"Vol. anual    : {pct(s['vol_anual'])}\n"
        f"Sharpe        : {s['sharpe']:.2f}\n"
        f"Sortino       : {s['sortino']:.2f}\n"
        f"Max drawdown  : {pct(s['max_drawdown'])}\n"
        f"Recuperacao   : {s['recuperacao_media_periodos']:.0f} periodos (media)\n"
        f"Capital final : US$ {s['capital_final']:,.2f}\n"
        f"Periodos      : {s['n_periodos']}"
    )
