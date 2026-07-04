# Biblioteca de Prompts Quant — Trading com IA

Os 12 prompts originais, organizados por **natureza** — porque isso muda quem deve
responder. A regra de ouro do projeto: **a IA gera ideias e leituras; o código calcula
os números.** Nenhuma métrica de performance (Sharpe, CAGR, drawdown, win rate) sai da
"cabeça" da IA — sai de `quant/` rodando sobre dados reais.

## Legenda
- 🧠 **IA pura** — geração criativa / análise qualitativa. A IA faz bem.
- 🧮 **Exige código + dados** — se a IA "responder" sem rodar `quant/`, os números são
  ALUCINAÇÃO. Sempre rodar o backtest/simulação de verdade.
- 🔀 **Híbrido** — a IA propõe, o código valida com números reais.

---

## 🧠 1. Geração de estratégia — *IA pura*
> Aja como um quant de hedge fund. Gere 3 estratégias de trading para **[mercado: cripto/ações/forex]**.
> Restrições: timeframe **[1D ou 1H]** · capital **[US$10.000]** · risco/trade **[1–2%]**.
> Para cada uma: (1) indicadores e configurações exatas; (2) regras de entrada/saída passo a passo;
> (3) lógica de stop-loss e take-profit; (4) condições de mercado em que funciona melhor.

➡️ Saída vira código: traduzir as regras num gerador de sinal em `quant/backtest.py` e **backtestar**.

## 🧮 2. Backtesting — *exige código + dados*
> Backtest desta estratégia: **[regras]**. Período: 5–10 anos. Métricas: CAGR, Sharpe, max drawdown, win rate.
> Resultado: tabela + resumo. Explique quando performa melhor/pior e o que a quebra.

➡️ **NÃO responder de cabeça.** Rodar `quant.backtest.run(...)` + `result.stats()`. Os números vêm daí.

## 🔀 3. Análise risco-retorno — *híbrido*
> Perfil de risco-retorno de **[estratégia]**: risco/trade, relação risco-retorno, padrões de drawdown.
> Sugira 3 melhorias p/ reduzir risco e 2 p/ aumentar retorno sem aumentar risco.

➡️ Números (drawdown, R:R) saem de `quant/metrics.py`; as sugestões são da IA.

## 🧠 4. Detecção de regime de mercado — *IA pura (com dados de apoio)*
> Condições atuais de **[ativo]**: tendência (alta/baixa/lateral), volatilidade, volume.
> Recomende o tipo de estratégia para esse ambiente e o que evitar agora.

➡️ IA lê; pode ancorar em indicadores calculados (médias, ATR, vol realizada) de `quant/`.

## 🔀 5. Estratégia multifatorial — *híbrido*
> Estratégia multifatorial: momentum + valor + volatilidade + tendência.
> Fórmula/lógica de cada fator, pesos em %, frequência de rebalanceamento, exemplo de portfólio.

➡️ IA desenha os fatores; código calcula os scores e rebalanceia sobre histórico.

## 🧮 6. Otimização de estratégia — *exige código + dados*
> Otimize **[estratégia]** p/ aumentar Sharpe e reduzir drawdown. Mexa em: configs de indicadores,
> timing de entrada/saída, filtros de tendência/volume/volatilidade. Mostre **antes vs. depois**.

➡️ Varredura de parâmetros real (grid/walk-forward). ⚠️ Cuidado com **overfitting** — validar fora da amostra.

## 🔀 7. Construção de portfólio — *híbrido*
> Portfólio diversificado com **[ativos]**. Tolerância **[baixa/média/alta]** · horizonte **[1–3 anos]**.
> Alocação %, retorno esperado, risco (vol + drawdown), e por que cada ativo entrou.

➡️ Retorno/vol/correlação vêm de dados reais; a narrativa de seleção é da IA.

## 🧮 8. Geração de setup de trade — *híbrido, com aviso*
> 3 trades de alta probabilidade p/ **[mercado]**: entrada, stop, take, R:R, raciocínio técnico + macro.

➡️ Entrada/stop/take ancorados em níveis reais (suporte/resistência, ATR). ⚠️ "Alta probabilidade"
não é garantia — sempre com R:R explícito e tamanho de posição pelo risco/trade.

## 🧮 9. Simulação de Monte Carlo — *exige código + dados*
> Monte Carlo sobre **[estratégia]**: prob. de perda, distribuição de retorno, pior caso. Robusta ou frágil?

➡️ Rodar `quant.montecarlo.simulate(result.returns)`. Reamostra retornos REAIS, não inventa.

## 🧮 10. Análise de drawdown — *exige código + dados*
> Drawdowns de **[estratégia]**: max drawdown, tempo médio de recuperação.
> 3 formas de reduzir + melhorias no sizing.

➡️ `quant.metrics.max_drawdown` / `avg_recovery_periods`. Sugestões de sizing são da IA.

## 🧠 11. Estratégia macro — *IA pura*
> Estratégia com macro: juros, inflação, crescimento. Como cada fator afeta os trades, sinais de
> entrada/saída, exemplos.

➡️ IA raciocina; se virar sistemático, os gatilhos precisam de série de dados macro real.

## 🧠 12. Detecção de alfa / vantagem — *IA pura*
> Oportunidades pouco exploradas em **[mercado]**: ineficiências comportamentais, lacunas de estrutura.
> 2 estratégias únicas, por que a maioria não vê, e como executar passo a passo.

➡️ IA propõe a hipótese; só vira "edge" depois de backtest + Monte Carlo confirmarem.

---

## Disciplina anti-ilusão (vale para todos)
1. **Número sem código rodado = alucinação.** Para 2, 6, 9, 10 (e os números de 3, 7, 8), rodar `quant/`.
2. **Backtest ≠ futuro.** Custos, slippage, regime e overfitting derrubam resultado real.
3. **Out-of-sample sempre.** Otimizou em 2015–2021? Valide em 2022–2026 antes de acreditar.
4. **Nada aqui é recomendação de investimento.** É pesquisa quantitativa.
