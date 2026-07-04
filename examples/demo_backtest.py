"""
Demo ponta-a-ponta: dado real -> estrategia -> metricas -> Monte Carlo.

Roda do diretorio raiz do projeto:
    python examples/demo_backtest.py PETR4.SA
    python examples/demo_backtest.py AAPL
    python examples/demo_backtest.py BTC-USD

Prova a tese do projeto: todo numero abaixo veio de calculo sobre preco historico,
nenhum foi "estimado" por IA.
"""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from quant import data, backtest, montecarlo  # noqa: E402

ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
start = sys.argv[2] if len(sys.argv) > 2 else "2015-01-01"

print(f"\n=== {ticker} | desde {start} | estrategia: SMA 50/200 ===\n")

prices = data.load(ticker, start=start, interval="1d")
print(f"Periodos carregados: {len(prices)}  ({prices.index[0].date()} -> {prices.index[-1].date()})")

signal = backtest.sma_crossover(prices, fast=50, slow=200)
result = backtest.run(prices, signal, timeframe="1d", initial=10_000.0, cost_bps=5.0)

from quant import metrics  # noqa: E402
stats = result.stats(risk_free=0.10)  # ~Selic; ajuste por mercado
print("\n--- PERFORMANCE (dados reais) ---")
print(metrics.format_summary(stats))
print(f"Win rate      : {stats['win_rate']*100:.1f}%  ({stats['n_trades']} trades)")
print(f"Profit factor : {stats['profit_factor']:.2f}")

print("\n--- MONTE CARLO (5.000 caminhos, bootstrap dos retornos reais) ---")
mc = montecarlo.simulate(result.returns, n_paths=5_000)
print(montecarlo.format_result(mc, initial=10_000.0))

print("\nLembrete: backtest != futuro garantido. Custos, slippage e regime de")
print("mercado mudam o resultado real. Isto e pesquisa, nao recomendacao.\n")
