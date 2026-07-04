"""
broker.py — adaptador de CONTA REAL (Ações B3 via MetaTrader 5 + Cripto via ccxt).

⚠️  NASCE DESLIGADO E INERTE. Três travas independentes impedem qualquer ordem real:
      1. `_EXEC_HABILITADO = False`  → trava no CÓDIGO (só eu mudo, junto com você, na Fase 2)
      2. `MODO_REAL=1` no secrets.env → trava na CONFIGURAÇÃO (você arma quando tiver certeza)
      3. confirmação humana + teto por ordem → trava na hora de enviar
    Sem chaves válidas, até a LEITURA (saldo/posições) não faz nada — degrada com elegância.

🔑  Chaves NUNCA no código/repositório. Ficam só em `secrets.env` (ignorado pelo git),
    lido em tempo de execução. Veja `secrets.env.example` e `CONTA_REAL_ROADMAP.md`.

Dependências OPCIONAIS (só instala quando for usar; o painel funciona sem elas):
    pip install ccxt            # cripto (Binance, Mercado Bitcoin, etc.)
    pip install MetaTrader5     # ações B3 (precisa do terminal MT5 aberto e logado)
"""
from pathlib import Path

# === TRAVA Nº 1 (código) — execução real fica desligada até a Fase 2, feita e testada junto ===
_EXEC_HABILITADO = False

_SECRETS = Path(__file__).resolve().parent.parent / "secrets.env"


def _load_secrets():
    cfg = {}
    if _SECRETS.exists():
        for line in _SECRETS.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip()
    return cfg


def config():
    c = _load_secrets()
    return {
        "modo_real": c.get("MODO_REAL", "0") == "1",
        "teto_ordem": float(c.get("TETO_ORDEM_BRL", "100") or 100),
        "cripto_exchange": c.get("CRIPTO_EXCHANGE", "binance"),
        "tem_cripto": bool(c.get("CRIPTO_API_KEY") and c.get("CRIPTO_API_SECRET")),
        "tem_b3": c.get("B3_MT5", "0") == "1",
    }


def status():
    """Resumo SEGURO pro painel — nunca expõe chave; só diz o que está conectado/armado."""
    c = config()
    return {
        "exec_habilitado": _EXEC_HABILITADO,
        "modo_real": c["modo_real"],
        "cripto_conectado": c["tem_cripto"],
        "b3_conectado": c["tem_b3"],
        "teto_ordem": c["teto_ordem"],
        "pronto_para_ordem": _EXEC_HABILITADO and c["modo_real"] and (c["tem_cripto"] or c["tem_b3"]),
    }


# ===================== LEITURA (Fase 1) — read-only, seguro =====================
def conta():
    """Saldo + posições reais. Só lê; nunca negocia. Sem config, volta vazio sem quebrar."""
    out = {"cripto": None, "b3": None, "erros": []}
    c = config()
    if c["tem_cripto"]:
        try:
            out["cripto"] = _cripto_conta()
        except Exception as e:
            out["erros"].append(f"cripto: {e}")
    if c["tem_b3"]:
        try:
            out["b3"] = _b3_conta()
        except Exception as e:
            out["erros"].append(f"b3: {e}")
    return out


def _cripto_client():
    import ccxt  # import preguiçoso: só exige a lib se for de fato usar cripto
    c = _load_secrets()
    ex = c.get("CRIPTO_EXCHANGE", "binance")
    klass = getattr(ccxt, ex)
    return klass({
        "apiKey": c["CRIPTO_API_KEY"],
        "secret": c["CRIPTO_API_SECRET"],
        "enableRateLimit": True,
    })


def _cripto_conta():
    cli = _cripto_client()
    bal = cli.fetch_balance()
    saldos = {k: v for k, v in bal.get("total", {}).items() if v and v > 0}
    return {"exchange": cli.id, "saldos": saldos}


def _b3_client():
    import MetaTrader5 as mt5  # import preguiçoso
    if not mt5.initialize():
        raise RuntimeError("MetaTrader 5 não conectou (terminal aberto e logado na corretora?)")
    return mt5


def _b3_conta():
    mt5 = _b3_client()
    info = mt5.account_info()
    posicoes = mt5.positions_get() or []
    return {
        "saldo": getattr(info, "balance", None),
        "patrimonio": getattr(info, "equity", None),
        "posicoes": [
            {"ativo": p.symbol, "qtd": p.volume, "preco": round(p.price_open, 4),
             "atual": round(p.price_current, 4)} for p in posicoes
        ],
    }


# ===================== ENVIO DE ORDEM (Fase 2/3) — TRAVADO =====================
class OrdemBloqueada(Exception):
    """Levantada quando uma ordem real é barrada por qualquer uma das travas."""


def enviar_ordem(mercado, ativo, lado, valor_brl, confirmacao=False):
    """
    Manda ordem REAL. Passa por TODAS as travas antes de qualquer envio.
      mercado: 'cripto' | 'b3'    lado: 'compra' | 'venda'
    Hoje, por segurança, para na trava nº 1 (`_EXEC_HABILITADO=False`): nada é enviado.
    Na Fase 2 a gente liga essa trava JUNTOS e testa com valor mínimo.
    """
    c = config()
    valor_brl = float(valor_brl or 0)
    if not c["modo_real"]:
        raise OrdemBloqueada("MODO_REAL desligado — o app está em modo TREINO. "
                             "Arme em secrets.env só quando tiver certeza.")
    if not confirmacao:
        raise OrdemBloqueada("falta a confirmação humana da ordem.")
    if valor_brl <= 0:
        raise OrdemBloqueada("valor inválido.")
    if valor_brl > c["teto_ordem"]:
        raise OrdemBloqueada(f"R$ {valor_brl:.2f} acima do teto por ordem "
                             f"(R$ {c['teto_ordem']:.2f}). Aumente o teto em secrets.env, com cuidado.")
    if mercado not in ("cripto", "b3"):
        raise OrdemBloqueada("mercado deve ser 'cripto' ou 'b3'.")
    if lado not in ("compra", "venda"):
        raise OrdemBloqueada("lado deve ser 'compra' ou 'venda'.")

    if not _EXEC_HABILITADO:
        raise OrdemBloqueada("execução real ainda DESLIGADA no código (trava nº 1). "
                             "Isto é de propósito: leitura (Fase 1) primeiro; ordem real só na Fase 2, "
                             "ligada e testada junto com valor mínimo.")

    # --- Fase 2/3: a partir daqui é envio real (só roda com _EXEC_HABILITADO=True) ---
    if mercado == "cripto":
        return _enviar_cripto(ativo, lado, valor_brl)
    return _enviar_b3(ativo, lado, valor_brl)


def _enviar_cripto(ativo, lado, valor_brl):
    cli = _cripto_client()
    preco = cli.fetch_ticker(ativo)["last"]
    qtd = valor_brl / preco
    side = "buy" if lado == "compra" else "sell"
    ordem = cli.create_order(ativo, "market", side, qtd)
    return {"ok": True, "mercado": "cripto", "ordem_id": ordem.get("id"), "qtd": qtd, "preco": preco}


def _enviar_b3(ativo, lado, valor_brl):
    mt5 = _b3_client()
    tick = mt5.symbol_info_tick(ativo)
    preco = tick.ask if lado == "compra" else tick.bid
    qtd = max(1, int(valor_brl / preco))  # B3 negocia em lotes inteiros
    req = {
        "action": mt5.TRADE_ACTION_DEAL, "symbol": ativo, "volume": float(qtd),
        "type": mt5.ORDER_TYPE_BUY if lado == "compra" else mt5.ORDER_TYPE_SELL,
        "price": preco, "deviation": 20, "type_filling": mt5.ORDER_FILLING_RETURN,
    }
    res = mt5.order_send(req)
    return {"ok": getattr(res, "retcode", None) == mt5.TRADE_RETCODE_DONE,
            "mercado": "b3", "ordem_id": getattr(res, "order", None), "qtd": qtd, "preco": preco}
