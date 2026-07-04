"""
Cotacoes em lote (watchlist "ao vivo") e veredito leigo por ativo.

"Ao vivo" = dados do Yahoo com pequeno atraso (cripto quase em tempo real; acoes
~15min). Cache curto em memoria pra nao martelar a fonte a cada atualizacao da tela.

O veredito junta o termometro (regime.detect) com as oportunidades (sizing.generate_setups)
num semaforo simples — verde/amarelo/vermelho — e um texto direto. Continua valendo a
regra de ouro: tudo vem do preco real; isto e leitura tecnica, NAO recomendacao garantida.
"""
from __future__ import annotations

import time

from . import data, regime, sizing

_cache: dict = {}
_TTL = 30  # segundos


def get_quotes(tickers: list[str]) -> dict:
    """ticker -> {price, change_pct}. Variacao = ultimo fechamento vs. o anterior."""
    import yfinance as yf

    now = time.time()
    out, need = {}, []
    for t in tickers:
        c = _cache.get(t)
        if c and now - c["ts"] < _TTL:
            out[t] = c["data"]
        else:
            need.append(t)

    if need:
        try:
            df = yf.download(need, period="1mo", interval="1d", progress=False,
                             group_by="ticker", auto_adjust=True, threads=True)
        except Exception:
            df = None
        for t in need:
            data = {"price": None, "change_pct": None, "spark": []}
            try:
                closes = (df[t]["Close"] if len(need) > 1 else df["Close"]).dropna()
                price, prev = float(closes.iloc[-1]), float(closes.iloc[-2])
                spark = [round(float(x), 4) for x in closes.values[-22:]]   # ~1 mês p/ mini-gráfico
                data = {"price": round(price, 2), "change_pct": round((price / prev - 1) * 100, 2),
                        "spark": spark}
            except Exception:
                pass
            out[t] = data
            if data["price"] is not None:   # não cacheia falha transitória (retenta depois)
                _cache[t] = {"ts": now, "data": data}
    return out


def _tf_params(tf: str):
    """tf -> (interval, inicio_analise, inicio_grafico, use_cache).
    Intraday (1h/15m) NAO usa cache (sempre fresco); diario usa cache."""
    import pandas as pd
    hoje = pd.Timestamp.today()
    d = lambda dias: (hoje - pd.Timedelta(days=dias)).strftime("%Y-%m-%d")
    if tf == "1h":
        return "1h", d(180), d(12), False    # ~6 meses p/ as medias, ~12 dias no grafico
    if tf == "15m":
        return "15m", d(50), d(3), False      # 15m so vai ate ~60 dias no Yahoo
    return "1d", "2022-01-01", "2025-09-01", True   # diario (padrao)


def verdict(ticker: str, com_grafico: bool = True, tf: str = "1d") -> dict:
    """Leitura completa e direta de um ativo: como esta + se vale + o que fazer.
    com_grafico=False pula a serie do grafico (usado no scan, mais rapido).
    tf: '1d' (diario, padrao), '1h' ou '15m' (intraday, dados sempre frescos)."""
    iv, ini_an, ini_ch, usar_cache = _tf_params(tf)
    reg = regime.detect(ticker, start=ini_an, interval=iv, use_cache=usar_cache)
    # rr=3 alinha o alvo da análise ao jeito 3x1 que o Wesley opera
    setups = sizing.generate_setups(ticker, start=ini_an, interval=iv, use_cache=usar_cache, rr=3.0)

    trend = reg["trend"]                 # alta / baixa / lateral
    vol = reg["volatility"]              # alta / normal / baixa
    n_op = setups["n_disparados"]
    saudavel = reg["sma50_above_sma200"]

    # Semaforo
    if trend == "alta" and (n_op >= 1 or saudavel) and vol != "alta":
        luz, titulo = "verde", "Momento favorável"
    elif trend == "baixa" or (vol == "alta" and trend != "alta"):
        luz, titulo = "vermelho", "Arriscado agora"
    else:
        luz, titulo = "amarelo", "Melhor observar"

    nome_dir = {"alta": "subindo", "baixa": "caindo", "lateral": "andando de lado"}[trend]
    nome_vol = {"alta": "muito instável", "normal": "com oscilação normal", "baixa": "bem calmo"}[vol]

    # Texto direto
    if luz == "verde":
        resumo = (f"Está {nome_dir} e {nome_vol}. Os indicadores estão a favor. "
                  + ("Há oportunidade de entrada agora (veja abaixo)." if n_op >= 1
                     else "Tendência saudável, mas sem um ponto de entrada claro neste momento."))
        oquefazer = ("Se for entrar, use o stop sugerido para limitar a perda."
                     if n_op >= 1 else "Pode acompanhar e esperar um recuo para entrar melhor.")
    elif luz == "vermelho":
        resumo = (f"Está {nome_dir} e {nome_vol}. Sinal ruim para comprar agora — "
                  "comprar contra a maré costuma sair caro.")
        oquefazer = "Melhor ficar de fora e esperar o cenário melhorar."
    else:
        resumo = (f"Está {nome_dir} e {nome_vol}. Sem direção clara o suficiente "
                  "para uma decisão segura.")
        oquefazer = "Observe e espere um sinal mais firme (subir com força ou recuar bastante)."

    # Oportunidade concreta (primeiro setup disparado)
    op = None
    for s in setups["setups"]:
        if s["disparado"]:
            z = s.get("sizing", {})
            op = {"nome": s["nome"], "racional": s["racional"],
                  "entrada": s["entrada"], "stop": s["stop"], "alvo": s["take_profit"],
                  "risco_retorno": s["risco_retorno"],
                  "quanto_comprar": z.get("unidades"), "valor": z.get("valor_posicao")}
            break

    # Plano pro GRÁFICO — sempre presente (mesmo sem gatilho, mostra os níveis de referência).
    # disparado=True => é pra valer agora; False => "se fosse entrar seria aqui, mas espere o gatilho".
    _s0 = setups["setups"][0] if setups["setups"] else None
    if op:
        plano = {**op, "disparado": True}
    elif _s0:
        plano = {"nome": "Níveis de referência", "disparado": False,
                 "entrada": _s0["entrada"], "stop": _s0["stop"], "alvo": _s0["take_profit"],
                 "risco_retorno": _s0["risco_retorno"]}
    else:
        plano = None

    # Série recente em CANDLES (OHLC) para o gráfico de velas do modal.
    # Diário: 1 vela = 1 dia. Intraday: 1 vela = 1h ou 15min (mostra a hora).
    intraday = iv != "1d"
    chart = {"dates": [], "candles": [], "prices": [], "intraday": intraday}
    if com_grafico:
        try:
            import pandas as pd
            df = data.load(ticker, start=ini_ch, interval=iv, use_cache=usar_cache)
            step = max(1, len(df) // 80)   # ~80 velas no máximo (legível no modal)
            sub = df.iloc[::step]
            if len(df) and sub.index[-1] != df.index[-1]:   # garante a vela MAIS recente
                sub = pd.concat([sub, df.iloc[[-1]]])
            o, h, lo, c = sub["Open"].values, sub["High"].values, sub["Low"].values, sub["Close"].values
            fmt = (lambda d: d.strftime("%d/%m %Hh")) if intraday else (lambda d: str(d.date()))
            chart = {
                "dates": [fmt(d) for d in sub.index],
                "candles": [[round(float(a), 4), round(float(b), 4), round(float(cc), 4), round(float(dd), 4)]
                            for a, b, cc, dd in zip(o, h, lo, c)],
                "prices": [round(float(x), 4) for x in c],
                "intraday": intraday,
            }
        except Exception:
            pass

    return {
        "ticker": ticker, "asof": reg["asof"], "price": reg["price"],
        "tf": tf, "intraday": intraday,
        "luz": luz, "titulo": titulo,
        "direcao": nome_dir, "instabilidade": nome_vol,
        "resumo": resumo, "o_que_fazer": oquefazer,
        "oportunidade": op,
        "plano": plano,
        "setups": [{"nome": s["nome"], "disparado": s["disparado"], "racional": s["racional"],
                    "entrada": s["entrada"], "stop": s["stop"], "alvo": s["take_profit"],
                    "porque_nao": s.get("motivo_nao_disparou")} for s in setups["setups"]],
        "atr": setups["atr14"],
        "chart": chart,
        "detalhes": {"tendencia": trend, "volatilidade": vol,
                     "volume": reg["volume"], "rsi": setups["rsi14"]},
    }


# Lista curada de ativos líquidos para o scanner de oportunidades.
SCAN_LIST = ["PETR4.SA", "VALE3.SA", "ITUB4.SA", "BBAS3.SA", "MGLU3.SA", "WEGE3.SA",
             "BBDC4.SA", "ABEV3.SA", "B3SA3.SA", "SUZB3.SA",
             "BTC-USD", "ETH-USD", "SOL-USD", "BNB-USD",
             "AAPL", "NVDA", "TSLA", "MSFT", "GOOGL", "AMZN"]

_scan_cache: dict = {"ts": 0.0, "data": []}
_SCAN_TTL = 600  # 10 min


def scan() -> list[dict]:
    """Varre a SCAN_LIST e devolve os ativos ordenados por atratividade técnica
    (verde + com oportunidade primeiro). Cache 10min — pesado para rodar toda hora."""
    now = time.time()
    if now - _scan_cache["ts"] < _SCAN_TTL and _scan_cache["data"]:
        return _scan_cache["data"]
    out = []
    for t in SCAN_LIST:
        try:
            v = verdict(t, com_grafico=False)
            out.append({"ticker": t, "luz": v["luz"], "titulo": v["titulo"],
                        "direcao": v["direcao"], "price": v["price"],
                        "tem_op": v["oportunidade"] is not None,
                        "op_nome": v["oportunidade"]["nome"] if v["oportunidade"] else None})
        except Exception:
            continue
    rank = {"verde": 0, "amarelo": 1, "vermelho": 2}
    out.sort(key=lambda x: (rank.get(x["luz"], 3), not x["tem_op"]))
    _scan_cache.update(ts=now, data=out)
    return out
