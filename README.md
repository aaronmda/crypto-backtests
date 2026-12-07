# crypto-backtests

Crypto strategy research done by AI agents: spot backtests on public Coinbase candles, a small Coinbase dip-buying bot (paper mode by default), and a set of [Freqtrade](https://www.freqtrade.io/) dry-run strategies, with the experiment logs that go with them (what worked, and what didn't).

> Built with Grok.

**Paper trading and research only. Nothing here is financial advice, and backtests are not guarantees.** Most of the strategies lose money after fees, and the logs say so. Every Freqtrade config in this repo has `dry_run: true` and empty exchange keys.

## Layout
| Path | What |
|---|---|
| `backtest/` | Spot backtest engine (`engine.py`), strategy families, experiment scripts and text reports. `RESULTS.md` and `EXPERIMENTS.md` hold the findings. Fees are modeled at 0.5% maker / 0.9% taker with 0.1% slippage; fills only count when a later bar trades through the limit. |
| `bot/` | Small-account Coinbase dip bot: 1h bars, BTC regime filter, Bollinger + RSI entry, exchange-side bracket exit, daily and cumulative loss limits, kill-switch file. Paper by default. See `bot/README.md`. |
| `freqtrade/` | Freqtrade dry-run configs (`configs/`), strategies (`strategies/`: mean reversion, relative discount, wick catcher, pre-move, perp ATR wick, daily SMA50, dip bot, shared data feeds), helper scripts, research scripts, deploy notes and `EXPERIMENTS.md`. |

## Run
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install pandas numpy requests coinbase-advanced-py pytest
python backtest/fetch.py          # download public Coinbase candles (no key needed)
python backtest/run.py            # run the backtests
python bot/run_bot.py             # paper loop (no keys)
python -m pytest -q bot/tests
```
The scripts were written against a working directory that held downloaded candle CSVs; those data files are not committed, so fetch them first. Some experiment logs reference scripts and result files that were not published.

For Freqtrade, install [freqtrade](https://www.freqtrade.io/en/stable/installation/) and point it at a config from `freqtrade/configs/` with the strategies folder as `--strategy-path`. See `freqtrade/README.md`.

Live mode in `bot/` is opt-in (`--live`) and needs a trade-only Coinbase CDP key in `COINBASE_API_KEY` / `COINBASE_API_SECRET` (see `.env.example`). Don't put real keys in any file in this repo.

## License
MIT
