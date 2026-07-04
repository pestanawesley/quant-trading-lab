"""
Painel web do Projecao de Acoes — Flask local (porta 5056).

Serve o painel e expoe os modulos de quant/ como API. Todo numero vem de calculo
sobre dados REAIS; a tela nunca mostra estimativa de IA.

Endpoints:
  GET /api/strategies          catalogo de estrategias + parametros
  GET /api/backtest            backtest + metricas + Monte Carlo + grafico
  GET /api/optimize            otimizacao walk-forward (out-of-sample)
  GET /api/regime              regime de mercado atual do ativo
  GET /api/portfolio           analise de carteira multi-ativo (POST-like via query)

Rodar:  python app/server.py   (ou o atalho .bat no Desktop)
"""
import math
import pathlib
import sys
import threading
import warnings
import webbrowser

warnings.filterwarnings("ignore")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from flask import Flask, jsonify, request, send_from_directory  # noqa: E402

from quant import (  # noqa: E402
    broker, data, backtest, factor, macro, mentor, metrics, montecarlo, news, optimize,
    paper, portfolio, quotes, regime, sizing, strategies,
)

STATIC = pathlib.Path(__file__).resolve().parent / "static"
app = Flask(__name__, static_folder=str(STATIC))


# --------------------------------------------------------------------------- #
# Helpers                                                                      #
# --------------------------------------------------------------------------- #

def _coerce(v):
    try:
        f = float(v)
        return int(f) if f.is_integer() else f
    except (ValueError, TypeError):
        return v


def _clean(d):
    out = {}
    for k, v in d.items():
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            out[k] = None
        elif isinstance(v, dict):
            out[k] = _clean(v)
        else:
            out[k] = v
    return out


def _strategy_params(name):
    return {k: _coerce(request.args.get(k, p.default))
            for k, p in strategies.get(name).params.items()}


# --------------------------------------------------------------------------- #
# Rotas                                                                        #
# --------------------------------------------------------------------------- #

@app.route("/")
def index():
    resp = send_from_directory(str(STATIC), "index.html")
    # nunca cachear o painel — o navegador sempre pega a versão mais recente
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp


@app.route("/sw.js")
def service_worker():
    # SW precisa ser servido na raiz pra ter escopo "/" (controla o app todo).
    resp = send_from_directory(str(STATIC), "sw.js")
    resp.headers["Content-Type"] = "application/javascript"
    resp.headers["Service-Worker-Allowed"] = "/"
    return resp


@app.route("/manifest.webmanifest")
def manifest():
    resp = send_from_directory(str(STATIC), "manifest.webmanifest")
    resp.headers["Content-Type"] = "application/manifest+json"
    return resp


@app.after_request
def _sem_cache(resp):
    resp.headers["Cache-Control"] = "no-store, max-age=0"
    return resp


@app.route("/api/strategies")
def api_strategies():
    return jsonify({
        name: {"label": s.label, "family": s.family,
               "params": {k: {"default": p.default, "grid": p.grid, "kind": p.kind}
                          for k, p in s.params.items()}}
        for name, s in strategies.REGISTRY.items()
    })


@app.route("/api/backtest")
def api_backtest():
    ticker = request.args.get("ticker", "AAPL").strip().upper()
    strat = request.args.get("strategy", "sma_crossover")
    start = request.args.get("start", "2015-01-01")
    cost_bps = float(request.args.get("cost_bps", 5))
    risk_free = float(request.args.get("risk_free", 0.10))

    if strat not in strategies.REGISTRY:
        return jsonify({"error": f"estrategia desconhecida: {strat}"}), 400
    try:
        prices = data.load(ticker, start=start, interval="1d")
        spec = strategies.get(strat)
        kwargs = _strategy_params(strat)
        signal = spec.fn(prices, **kwargs)
        result = backtest.run(prices, signal, "1d", 10_000.0, cost_bps)
    except Exception as e:
        return jsonify({"error": str(e)}), 400

    stats = result.stats(risk_free=risk_free)
    eq = metrics.equity_curve(result.returns, 10_000.0)
    dd = metrics.drawdown_series(result.returns)
    eq_b = metrics.equity_curve(prices["Close"].pct_change().fillna(0.0), 10_000.0)
    idx = eq.index
    step = max(1, len(idx) // 600)
    mc = montecarlo.simulate(result.returns, n_paths=5_000)

    return jsonify(_clean({
        "ticker": ticker, "strategy": spec.label, "params": kwargs,
        "period": {"start": str(idx[0].date()), "end": str(idx[-1].date()), "n": int(len(idx))},
        "stats": stats,
        "chart": {
            "dates": [str(d.date()) for d in idx[::step]],
            "equity": [round(float(x), 2) for x in eq.values[::step]],
            "benchmark": [round(float(x), 2) for x in eq_b.values[::step]],
            "drawdown": [round(float(x) * 100, 2) for x in dd.values[::step]],
        },
        "montecarlo": {k: v for k, v in mc.items() if not k.startswith("_")},
    }))


@app.route("/api/optimize")
def api_optimize():
    ticker = request.args.get("ticker", "AAPL").strip().upper()
    strat = request.args.get("strategy", "ema_crossover")
    start = request.args.get("start", "2015-01-01")
    metric = request.args.get("metric", "sharpe")
    n_folds = int(request.args.get("n_folds", 5))
    cost_bps = float(request.args.get("cost_bps", 5))
    risk_free = float(request.args.get("risk_free", 0.10))

    if strat not in strategies.REGISTRY:
        return jsonify({"error": f"estrategia desconhecida: {strat}"}), 400
    try:
        prices = data.load(ticker, start=start, interval="1d")
        grid = optimize.grid_search(prices, strat, metric, cost_bps, risk_free)
        wf = optimize.walk_forward(prices, strat, metric, n_folds, 0.7, cost_bps, risk_free)
    except Exception as e:
        return jsonify({"error": str(e)}), 400

    oos = wf.stats(risk_free)
    return jsonify(_clean({
        "ticker": ticker, "strategy": strategies.get(strat).label, "metric": metric,
        "in_sample_best": {"params": grid["best_params"], "score": round(grid["best_score"], 3),
                           "tested": grid["tested"]},
        "in_sample_ranking": grid["ranking"],
        "walk_forward": {
            "folds": wf.folds,
            "oos_aggregate": {"sharpe": oos.get("sharpe"), "cagr": oos.get("cagr"),
                              "max_drawdown": oos.get("max_drawdown"),
                              "retorno_total": oos.get("retorno_total")},
        },
    }))


@app.route("/api/regime")
def api_regime():
    ticker = request.args.get("ticker", "AAPL").strip().upper()
    start = request.args.get("start", "2018-01-01")
    try:
        return jsonify(_clean(regime.detect(ticker, start)))
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/portfolio")
def api_portfolio():
    raw = request.args.get("tickers", "AAPL,MSFT,GLD,TLT")
    tickers = [t.strip().upper() for t in raw.split(",") if t.strip()]
    start = request.args.get("start", "2018-01-01")
    risk_free = float(request.args.get("risk_free", 0.10))
    rebalance = request.args.get("rebalance", "ME")
    do_opt = request.args.get("optimize", "0") in ("1", "true")

    weights = None
    if request.args.get("weights"):
        try:
            parts = [float(x) for x in request.args.get("weights").split(",")]
            weights = dict(zip(tickers, parts))
        except ValueError:
            return jsonify({"error": "pesos invalidos (use ex.: 0.4,0.3,0.2,0.1)"}), 400

    try:
        res = portfolio.analyze(tickers, weights, start, risk_free, rebalance)
        if do_opt:
            res["max_sharpe"] = portfolio.optimize_max_sharpe(tickers, start, risk_free, 12_000)
    except Exception as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(_clean(res))


@app.route("/api/setups")
def api_setups():
    ticker = request.args.get("ticker", "AAPL").strip().upper()
    risk = float(request.args.get("risk_per_trade", 0.01))
    atr_mult = float(request.args.get("atr_mult", 2.0))
    rr = float(request.args.get("rr", 2.0))
    capital = float(request.args.get("capital", 10_000))
    try:
        return jsonify(_clean(sizing.generate_setups(
            ticker, capital=capital, risk_per_trade=risk, atr_mult=atr_mult, rr=rr)))
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/factor")
def api_factor():
    raw = request.args.get("tickers", "AAPL,MSFT,NVDA,KO,JNJ,XOM,GLD")
    tickers = [t.strip().upper() for t in raw.split(",") if t.strip()]
    start = request.args.get("start", "2018-01-01")
    weights = None
    if request.args.get("weights"):
        try:
            keys = ["momentum", "tendencia", "baixa_vol", "valor"]
            weights = dict(zip(keys, [float(x) for x in request.args["weights"].split(",")]))
        except ValueError:
            return jsonify({"error": "pesos invalidos (4 numeros: mom,tend,lowvol,valor)"}), 400
    try:
        return jsonify(_clean(factor.rank(tickers, start, weights)))
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/macro")
def api_macro():
    try:
        return jsonify(_clean(macro.snapshot()))
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/quotes")
def api_quotes():
    raw = request.args.get("tickers", "")
    tickers = [t.strip().upper() for t in raw.split(",") if t.strip()]
    if not tickers:
        return jsonify({"error": "informe tickers"}), 400
    try:
        return jsonify(_clean(quotes.get_quotes(tickers)))
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/analyze")
def api_analyze():
    ticker = request.args.get("ticker", "").strip().upper()
    if not ticker:
        return jsonify({"error": "informe um ticker"}), 400
    tf = request.args.get("tf", "1d")
    if tf not in ("1d", "1h", "15m"):
        tf = "1d"
    try:
        return jsonify(_clean(quotes.verdict(ticker, tf=tf)))
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/news")
def api_news():
    cat = request.args.get("cat", "tudo")
    try:
        return jsonify(news.get_news(cat))
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/agenda")
def api_agenda():
    try:
        return jsonify({"agenda": news.get_agenda(12), "cenarios": news.get_cenarios()})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/scan")
def api_scan():
    try:
        return jsonify({"chances": quotes.scan()})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/paper")
def api_paper():
    try:
        return jsonify(paper.estado())
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/paper/comprar", methods=["POST"])
def api_paper_comprar():
    p = request.get_json(force=True, silent=True) or {}
    try:
        return jsonify(paper.comprar(p.get("ticker", "").strip().upper(),
                                     p.get("risco", p.get("valor")),
                                     p.get("stop_pct"), p.get("rr"),
                                     p.get("motivo", ""), p.get("emocao", "")))
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/paper/fechar", methods=["POST"])
def api_paper_fechar():
    p = request.get_json(force=True, silent=True) or {}
    try:
        return jsonify(paper.fechar(p.get("ticker", "").strip().upper()))
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/paper/reset", methods=["POST"])
def api_paper_reset():
    try:
        return jsonify(paper.reset())
    except Exception as e:
        return jsonify({"error": str(e)}), 400


# ---- CONTA REAL (nasce desligada; ver quant/broker.py e CONTA_REAL_ROADMAP.md) ----
@app.route("/api/real/status")
def api_real_status():
    try:
        return jsonify(broker.status())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/real/conta")
def api_real_conta():
    try:
        return jsonify(broker.conta())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/real/ordem", methods=["POST"])
def api_real_ordem():
    p = request.get_json(force=True, silent=True) or {}
    try:
        return jsonify(broker.enviar_ordem(p.get("mercado"), p.get("ativo"), p.get("lado"),
                                           p.get("valor_brl"), bool(p.get("confirmacao"))))
    except broker.OrdemBloqueada as e:
        return jsonify({"bloqueada": True, "motivo": str(e)}), 403
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/clientinfo", methods=["POST"])
def api_clientinfo():
    """Diagnóstico: registra o tamanho REAL da tela do usuário (pro dev reproduzir)."""
    import json as _json
    import datetime as _dt
    p = request.get_json(force=True, silent=True) or {}
    try:
        info = {"w": p.get("w"), "h": p.get("h"), "dpr": p.get("dpr"),
                "sw": p.get("sw"), "sh": p.get("sh"), "ua": (p.get("ua") or "")[:160],
                "ts": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        (pathlib.Path(__file__).resolve().parent.parent / "clientinfo.json").write_text(
            _json.dumps(info, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return jsonify({"ok": True})


@app.route("/api/chat", methods=["POST"])
def api_chat():
    payload = request.get_json(force=True, silent=True) or {}
    msg = (payload.get("mensagem") or "").strip()
    hist = payload.get("historico") or []
    if not msg:
        return jsonify({"error": "mensagem vazia"}), 400
    try:
        return jsonify(mentor.responder(msg, hist))
    except Exception as e:
        return jsonify({"error": str(e)}), 400


def _open_browser_when_ready():
    """Espera o servidor de fato responder na porta antes de abrir o navegador.
    Sem isso o Chrome abria cedo demais e mostrava 'nao foi possivel conectar'."""
    import socket
    import time
    for _ in range(60):  # tenta por ate ~30s enquanto pandas/yfinance carregam
        try:
            with socket.create_connection(("127.0.0.1", 5056), timeout=0.5):
                break
        except OSError:
            time.sleep(0.5)
    webbrowser.open("http://127.0.0.1:5056")


if __name__ == "__main__":
    print("\n  ============================================================")
    print("   PAINEL PROJECAO DE ACOES")
    print("   Carregando... o navegador abre sozinho em alguns segundos.")
    print("   Se nao abrir, copie este endereco no Chrome:")
    print("       http://127.0.0.1:5056")
    print("   (Para fechar o painel, feche esta janela preta.)")
    print("  ============================================================\n")
    threading.Thread(target=_open_browser_when_ready, daemon=True).start()
    try:
        app.run(host="127.0.0.1", port=5056, debug=False)
    except OSError as e:
        print(f"\n  ERRO ao iniciar: {e}")
        print("  Provavel causa: o painel ja esta aberto em outra janela.")
        input("\n  Pressione ENTER para fechar...")
