# -*- coding: utf-8 -*-
"""
Carteira SIMULADA (paper trading) — opera com preço REAL e dinheiro de mentira, em R$.

Modelo "3 por 1" (risco/retorno 3:1), pensado pro Wesley:
o usuário diz QUANTO QUER ARRISCAR (em R$). O sistema monta a operação pra que,
se der errado, ele perca esse valor (stop), e se der certo, ganhe 3x (alvo).
Assim mesmo acertando 1 a cada 3 vezes ele empata — a lição central do 3x1.

Prova o fluxo "Faro sugere → Wesley aprova → sistema executa → acompanha o resultado"
SEM risco e SEM depender da API da corretora. Persiste em paper.json.
"""
import json
import os
from datetime import datetime

ARQ = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "paper.json")
BANCA_INICIAL = 10_000.0   # R$ de treino (fácil de mudar)
RR = 3.0                   # risco/retorno: arrisca 1 pra ganhar 3
SCHEMA = 3                 # versão do modelo; paper.json mais antigo é migrado (recomeça)


def _novo():
    return {"v": SCHEMA, "banca_inicial": BANCA_INICIAL, "caixa": BANCA_INICIAL,
            "posicoes": {}, "historico": []}


def _carrega():
    try:
        with open(ARQ, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, json.JSONDecodeError):
        return _novo()
    # modelo antigo (banca em "pontos") → recomeça no modelo novo (R$ + 3x1)
    if d.get("v") != SCHEMA:
        return _novo()
    return d


def _salva(d):
    with open(ARQ, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


def _stop_pct(ticker):
    """Distância padrão do stop por tipo de ativo (mais volátil = stop mais largo)."""
    t = (ticker or "").upper()
    if t.endswith("-USD"):   # cripto
        return 0.08
    if t.endswith("=X"):     # moedas
        return 0.02
    return 0.05              # ações / ETFs


def _precos(tickers):
    """Preços atuais em lote (cotação real); cai no último fechamento se a cotação ao vivo falhar."""
    tickers = list(tickers)
    if not tickers:
        return {}
    from . import quotes, data
    q = quotes.get_quotes(tickers)
    out = {}
    for t in tickers:
        preco = (q.get(t, {}) or {}).get("price")
        if preco is None:
            try:
                preco = float(data.load(t, start="2026-04-01")["Close"].iloc[-1])
            except Exception:
                preco = None
        out[t] = preco
    return out


def _agora():
    return datetime.now().strftime("%d/%m %H:%M")


def estado():
    """Foto da carteira: caixa, posições marcadas a mercado (P&L ao vivo em R$), patrimônio, histórico."""
    d = _carrega()
    precos = _precos(d["posicoes"].keys())
    posicoes, valor_posicoes = [], 0.0
    for tk, p in d["posicoes"].items():
        atual = precos.get(tk) or p["entrada"]
        valor_atual = p["qtd"] * atual
        valor_posicoes += valor_atual
        pl_valor = valor_atual - p["valor_investido"]
        pl_pct = (atual / p["entrada"] - 1) * 100 if p["entrada"] else 0.0
        risco = p.get("risco", 0.0)
        alvo_valor = p.get("alvo_valor", risco * RR)
        stop, alvo = p.get("stop"), p.get("alvo")
        bateu = None
        if alvo and atual >= alvo:
            bateu = "alvo"
        elif stop and atual <= stop:
            bateu = "stop"
        # progresso entre o stop (0%) e o alvo (100%) — pra barra visual
        progresso = None
        if stop and alvo and alvo > stop:
            progresso = max(0.0, min(100.0, (atual - stop) / (alvo - stop) * 100))
        posicoes.append({
            "ticker": tk, "qtd": round(p["qtd"], 6), "entrada": round(p["entrada"], 4),
            "atual": round(atual, 4), "valor_investido": round(p["valor_investido"], 2),
            "valor_atual": round(valor_atual, 2), "pl_valor": round(pl_valor, 2),
            "pl_pct": round(pl_pct, 2), "stop": stop, "alvo": alvo,
            "risco": round(risco, 2), "alvo_valor": round(alvo_valor, 2),
            "progresso": round(progresso, 1) if progresso is not None else None,
            "aberto_em": p.get("aberto_em"), "bateu": bateu,
            "motivo": p.get("motivo", ""), "emocao": p.get("emocao", ""),
        })
    patrimonio = d["caixa"] + valor_posicoes
    # estatísticas reais sobre as operações JÁ FECHADAS (o espelho honesto do trader)
    fechadas = [h for h in d["historico"] if h.get("acao") == "venda" and h.get("resultado") is not None]
    stats = None
    if fechadas:
        n = len(fechadas)
        ganhos = [h for h in fechadas if h["resultado"] > 0]
        perdas = [h for h in fechadas if h["resultado"] <= 0]
        soma_ganhos = sum(h["resultado"] for h in ganhos)
        soma_perdas = abs(sum(h["resultado"] for h in perdas))
        # espelho emoção -> resultado: taxa de acerto por estado emocional na entrada
        por_emocao = {}
        for h in fechadas:
            e = (h.get("emocao") or "").strip()
            if not e:
                continue
            por_emocao.setdefault(e, {"n": 0, "w": 0})
            por_emocao[e]["n"] += 1
            if h["resultado"] > 0:
                por_emocao[e]["w"] += 1
        emocoes = [{"emocao": e, "n": v["n"], "win": round(v["w"] / v["n"] * 100)}
                   for e, v in por_emocao.items() if v["n"] >= 2]
        emocoes.sort(key=lambda x: (-x["win"], -x["n"]))
        win_rate = len(ganhos) / n * 100
        # com 3x1, o ponto de equilíbrio de acerto é 1/(1+3) = 25%
        stats = {
            "n": n, "acertos": len(ganhos), "erros": len(perdas),
            "win_rate": round(win_rate, 1),
            "empate_em": round(100 / (1 + RR)),   # % de acerto que empata no 3x1 (=25)
            "profit_factor": round(soma_ganhos / soma_perdas, 2) if soma_perdas > 0 else None,
            "ganho_total": round(soma_ganhos, 2),
            "perda_total": round(soma_perdas, 2),
            "resultado_total": round(soma_ganhos - soma_perdas, 2),
            "melhor": round(max(h["resultado"] for h in fechadas), 2),
            "pior": round(min(h["resultado"] for h in fechadas), 2),
            "por_emocao": emocoes,
        }
    return {
        "banca_inicial": d["banca_inicial"], "caixa": round(d["caixa"], 2),
        "patrimonio": round(patrimonio, 2),
        "lucro_total": round(patrimonio - d["banca_inicial"], 2),
        "lucro_pct": round((patrimonio / d["banca_inicial"] - 1) * 100, 2),
        "rr": RR,
        "posicoes": sorted(posicoes, key=lambda x: -x["pl_valor"]),
        "historico": d["historico"][:30],
        "stats": stats,
    }


def comprar(ticker, risco, stop_pct=None, rr=None, motivo="", emocao=""):
    """Abre uma operação: o usuário arrisca `risco` (R$); se acertar, ganha rr× (padrão 3).
    stop_pct = quão larga é a operação (cair sp% = perder o risco); rr = quanto ganha por 1 de risco."""
    d = _carrega()
    preco = _precos([ticker]).get(ticker)
    if not preco:
        raise ValueError(f"sem cotação para {ticker} agora")
    risco = float(risco)
    if risco <= 0:
        raise ValueError("o valor a arriscar precisa ser positivo")
    if ticker in d["posicoes"]:
        raise ValueError("você já tem uma operação aberta nesse ativo — feche antes de abrir outra")
    sp = float(stop_pct) if stop_pct else _stop_pct(ticker)
    sp = max(0.005, min(0.5, sp))               # trava de segurança: stop entre 0,5% e 50%
    r = float(rr) if rr else RR
    r = max(0.5, min(10.0, r))                  # alvo entre 0,5x e 10x o risco
    investido = risco / sp                      # tamanho da posição p/ que cair sp% = perder o risco
    if investido > d["caixa"] + 1e-6:
        raise ValueError(
            f"arriscar R$ {risco:,.0f} nesse ativo exige pôr R$ {investido:,.0f} na mesa — "
            f"mais que sua banca livre (R$ {d['caixa']:,.0f}). Arrisque menos."
            .replace(",", "."))
    qtd = investido / preco
    stop_price = preco * (1 - sp)
    alvo_price = preco * (1 + r * sp)           # r por 1
    d["posicoes"][ticker] = {
        "qtd": qtd, "entrada": preco, "valor_investido": investido,
        "risco": risco, "stop_pct": sp, "rr": r, "alvo_valor": r * risco,
        "stop": stop_price, "alvo": alvo_price,
        "aberto_em": _agora(), "motivo": (motivo or "").strip()[:200], "emocao": emocao or "",
    }
    d["caixa"] -= investido
    d["historico"].insert(0, {"quando": _agora(), "acao": "compra", "ticker": ticker,
                              "preco": round(preco, 4), "risco": round(risco, 2),
                              "motivo": (motivo or "").strip()[:200], "emocao": emocao or ""})
    _salva(d)
    return estado()


def fechar(ticker):
    """Fecha a operação. Respeita o plano 3x1: o resultado é limitado ao stop (−risco) ou alvo (+3×risco)."""
    d = _carrega()
    pos = d["posicoes"].get(ticker)
    if not pos:
        raise ValueError("não há posição nesse ativo")
    preco_real = _precos([ticker]).get(ticker) or pos["entrada"]
    # respeita o plano: não perde mais que o stop nem ganha mais que o alvo
    preco = preco_real
    if pos.get("stop") and preco <= pos["stop"]:
        preco = pos["stop"]
    elif pos.get("alvo") and preco >= pos["alvo"]:
        preco = pos["alvo"]
    valor_atual = pos["qtd"] * preco
    resultado = valor_atual - pos["valor_investido"]
    d["caixa"] += valor_atual
    desfecho = "alvo" if (pos.get("alvo") and preco_real >= pos["alvo"]) else \
               "stop" if (pos.get("stop") and preco_real <= pos["stop"]) else "manual"
    d["historico"].insert(0, {"quando": _agora(), "acao": "venda", "ticker": ticker,
                              "preco": round(preco, 4), "valor": round(valor_atual, 2),
                              "resultado": round(resultado, 2),
                              "resultado_pct": round((preco / pos["entrada"] - 1) * 100, 2),
                              "risco": round(pos.get("risco", 0.0), 2), "desfecho": desfecho,
                              "motivo": pos.get("motivo", ""), "emocao": pos.get("emocao", "")})
    del d["posicoes"][ticker]
    _salva(d)
    return estado()


def reset():
    _salva(_novo())
    return estado()
