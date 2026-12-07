# Coinbase small-account dip bot (paper by default)

Strategy (from ./backtest, see RESULTS.md — backtests are not guarantees):
- 1h closed bars, 10 USD pairs (DOGE XLM BTC ETH SOL XRP AVAX LINK SUI ADA), one position at a time, whole USD balance.
- Regime: only buy when BTC-USD 1h close > EMA(200).
- Entry: close < Bollinger(20, 2.0) lower band AND Wilder RSI(14) < 25 -> pick lowest-RSI pair ->
  post-only limit buy at min(close*0.995, best bid). Cancel if unfilled after 4 bars.
- Exit: exchange-side trigger-bracket sell: take-profit limit +3.5% (maker), stop trigger -8%.
  Software watchdog market-sells if bid < stop*0.995; time stop market-sells after 72h.
- Refuses entries whose TP would net < $0.10 after maker fees.
- Risk: max one position, $3 UTC-daily realized loss -> no new entries that day, $6 cumulative loss -> halt,
  $40 notional cap, kill switch file `bot/KILL` blocks new entries and cancels a pending entry.

Run (from the repository root):
    . .venv/bin/activate
    python bot/run_bot.py                 # paper loop (default), polls every 30s
    python bot/run_bot.py status          # status report
    python -m pytest -q bot/tests         # unit tests
    python bot/tests/live_paper_smoke.py  # forced-signal paper run on live public prices
    python bot/run_bot.py --live          # REAL ORDERS (needs keys, see below)
    python bot/run_bot.py flatten --live  # cancel exits and market-sell open position

Live: export COINBASE_API_KEY="organizations/.../apiKeys/..." and COINBASE_API_SECRET="-----BEGIN EC PRIVATE KEY-----\n..."
from a Coinbase CDP API key with View + Trade permission ONLY (no Transfer/Withdraw). Hold USD (not DOGE) in the account.
Logs: bot/logs/trades_<mode>.csv, events_<mode>.jsonl, bot.log. State: bot/state/state_<mode>.json.
