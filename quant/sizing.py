"""
Sizing por risco e geracao de setups de trade (prompt 8 de PROMPTS.md).

Filosofia: o trader define quanto do capital aceita perder POR TRADE (1-2%); o stop
sai da volatilidade real (ATR), nao de um chute; o tamanho da posicao e consequencia
matematica dos dois. E os setups so "disparam" se a condicao tecnica existir agora —
NAO forcamos 3 trades quando o mercado nao oferece (isso seria inventar oportunidade).
"""
from __future__ import annotations

from . import data
from .strategies import _atr, _rsi


def position_size(capital: float, risk_per_trade: float, entry: float, stop: float) -> dict:
    """
    capital        : capital total (ex.: 10000)
    risk_per_trade : fracao arriscada por trade (ex.: 0.01 = 1%)
    entry, stop    : precos de entrada e stop.
    Retorna quantas unidades comprar para que, se o stop bater, a perda seja
    exatamente risk_per_trade do capital.
    """
    risk_cash = capital * risk_per_trade
    per_unit_risk = abs(entry - stop)
    if per_unit_risk <= 0:
        raise ValueError("stop nao pode ser igual a entrada")
    units = risk_cash / per_unit_risk
    notional = units * entry
    return {
        "risco_em_dinheiro": round(risk_cash, 2),
        "risco_por_unidade": round(per_unit_risk, 4),
        "unidades": round(units, 4),
        "valor_posicao": round(notional, 2),
        "exposicao_pct_capital": round(notional / capital * 100, 1),
    }


def generate_setups(ticker: str, start: str = "2022-01-01", capital: float = 10_000.0,
                    risk_per_trade: float = 0.01, atr_mult: float = 2.0,
                    rr: float = 2.0, interval: str = "1d", use_cache: bool = True) -> dict:
    """
    Avalia 3 setups classicos no estado ATUAL do ativo. Cada um so aparece como
    'disparado' se sua condicao tecnica estiver presente. Entrada/stop/take saem de
    niveis reais (preco, ATR, Donchian); o sizing vem de position_size().
    """
    px = data.load(ticker, start=start, interval=interval, use_cache=use_cache)
    close = px["Close"]
    price = float(close.iloc[-1])
    atr = float(_atr(px, 14).iloc[-1])
    sma200 = float(close.rolling(200).mean().iloc[-1])
    sma50 = float(close.rolling(50).mean().iloc[-1])
    rsi = float(_rsi(close, 14).iloc[-1])
    don_hi = float(close.rolling(20).max().iloc[-2])   # maxima ate ontem
    bb_ma = float(close.rolling(20).mean().iloc[-1])
    bb_lo = bb_ma - 2.0 * float(close.rolling(20).std().iloc[-1])

    uptrend = price > sma200 and sma50 > sma200

    setups = []

    # 1) Recuo dentro da alta (comprar a queda dentro da tendencia).
    cond1 = uptrend and rsi < 45
    setups.append(_build(
        "Recuo dentro da alta", cond1,
        "O ativo está em alta (acima da média de 200 dias), mas deu uma respirada pra baixo "
        "— chance de entrar mais barato sem brigar com a tendência.",
        entry=price, stop=price - atr_mult * atr, capital=capital,
        risk_per_trade=risk_per_trade, rr=rr,
        nao_porque=None if cond1 else
        ("não está em tendência de alta" if not uptrend else "ainda não recuou o suficiente")))

    # 2) Rompimento de topo (seguir forca).
    cond2 = price >= don_hi
    setups.append(_build(
        "Rompimento de topo", cond2,
        "O preço superou a máxima dos últimos 20 dias — sinal de força; a alta pode continuar.",
        entry=price, stop=price - atr_mult * atr, capital=capital,
        risk_per_trade=risk_per_trade, rr=rr,
        nao_porque=None if cond2 else "ainda não rompeu a máxima de 20 dias"))

    # 3) Repique de fundo (comprar exagero de baixa).
    cond3 = price <= bb_lo
    setups.append(_build(
        "Repique de fundo", cond3,
        "O preço caiu rápido demais, abaixo do normal — candidato a um repique de curto prazo.",
        entry=price, stop=price - atr_mult * atr, capital=capital,
        risk_per_trade=risk_per_trade, rr=rr,
        nao_porque=None if cond3 else "ainda não caiu o suficiente para um repique"))

    n_active = sum(1 for s in setups if s["disparado"])
    return {
        "ticker": ticker, "asof": str(close.index[-1].date()),
        "price": round(price, 2), "atr14": round(atr, 2), "rsi14": round(rsi, 1),
        "trend": "alta" if uptrend else "fora de alta",
        "n_disparados": n_active, "setups": setups,
        "nota": "Setups disparados sao oportunidades tecnicas, NAO garantia. "
                "Sempre confira liquidez, noticias e o contexto macro.",
    }


def _build(nome, cond, racional, entry, stop, capital, risk_per_trade, rr, nao_porque):
    risk = entry - stop
    take = entry + rr * risk
    out = {
        "nome": nome, "disparado": bool(cond), "racional": racional,
        "entrada": round(entry, 2), "stop": round(stop, 2),
        "take_profit": round(take, 2), "risco_retorno": f"1:{rr:.0f}",
    }
    if cond:
        out["sizing"] = position_size(capital, risk_per_trade, entry, stop)
    else:
        out["motivo_nao_disparou"] = nao_porque
    return out
