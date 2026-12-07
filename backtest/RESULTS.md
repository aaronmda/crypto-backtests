# Backtest results (computed 2026-11-13; BACKTEST, not guarantees)
Data: Coinbase Exchange public candles, 10 USD pairs, 15m & 1h for last 365d, 6h for ~3y (data/).
Fills: maker limit buys fill only if a later bar trades THROUGH the limit (4-bar timeout); TP = maker limit (strictly through,
not on the entry bar); stop = taker at stop or gap open, minus 0.1% slippage; same-bar TP+SL = loss; fees 0.5% maker / 0.9% taker.
Split: first 60% train / last 40% test (1h/15m test = 2026-06-20..2026-11-13). Market context: every pair fell 31-68% over the year.
Per-strategy table: backtest/summary_table.csv (one parameter set per strategy/timeframe chosen on TRAIN across all pairs;
totals sum 10 independent $30.77 accounts). Candidate deep-dive: backtest/candidate_report.txt.
