"""
Carregamento de dados de mercado — dados REAIS, com cache local em disco.

Fonte: yfinance (Yahoo Finance), gratis. Cobre acoes EUA, B3 (sufixo .SA, ex.: PETR4.SA),
ETFs, indices e cripto (ex.: BTC-USD). Forex via pares tipo "EURUSD=X".

O cache evita rebaixar a mesma serie toda hora e deixa o backtest reproduzivel.
"""
from __future__ import annotations

import pathlib

import pandas as pd

CACHE_DIR = pathlib.Path(__file__).resolve().parent.parent / "data_cache"
CACHE_DIR.mkdir(exist_ok=True)


def load(ticker: str, start: str = "2015-01-01", end: str | None = None,
         interval: str = "1d", use_cache: bool = True) -> pd.DataFrame:
    """
    Baixa OHLCV de um ticker. Retorna DataFrame com colunas
    Open/High/Low/Close/Volume indexado por data.

    Levanta erro claro se nao vier dado (ticker errado, mercado fechado, etc.) —
    melhor falhar alto do que devolver serie vazia que vira metrica fantasma.
    """
    import yfinance as yf

    end = end or pd.Timestamp.today().strftime("%Y-%m-%d")
    cache_file = CACHE_DIR / f"{ticker.replace('/', '_')}_{interval}_{start}_{end}.parquet"

    if use_cache and cache_file.exists():
        return pd.read_parquet(cache_file)

    df = yf.download(ticker, start=start, end=end, interval=interval,
                     auto_adjust=True, progress=False)
    if df is None or df.empty:
        raise ValueError(
            f"Nenhum dado retornado para '{ticker}' ({start}..{end}, {interval}). "
            f"Confira o ticker (B3 usa sufixo .SA, cripto usa -USD)."
        )

    # yfinance as vezes devolve colunas MultiIndex quando ha 1 ticker; normaliza.
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()

    try:
        df.to_parquet(cache_file)
    except Exception:
        pass  # cache e otimizacao, nao requisito

    return df


def returns_from_prices(close: pd.Series) -> pd.Series:
    """Retornos simples periodo a periodo a partir dos precos de fechamento."""
    return close.pct_change().dropna()
