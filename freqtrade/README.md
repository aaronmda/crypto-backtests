# Freqtrade paper (dry-run) tests — Coinbase

Separate from the existing paper bot in `.`.  
Freqtrade 2026.10 is installed in `./.venv` (GPL-3.0; kept as its own program, not copied into our bot).  
**Paper only:** both configs have `dry_run: true` and empty API keys. `start_dryrun.sh` refuses to start if either of those is wrong. Nothing here can place a real Coinbase order or move funds.

The existing paper loop (`./bot/run_bot.py` and `bot/watchdog.sh`) is not started, stopped, or edited by these scripts.

## What's running

Two dry-run instances, plus a small watchdog:

| Instance | Strategy | Timeframe | Config | Log | SQLite trade DB |
|---|---|---|---|---|---|
| meanrev | `MeanRevBBRsi` (same rules as the main paper bot) | 1h | `config_meanrev.json` | `user_data/logs/meanrev.log` | `user_data/tradesv3.meanrev.dryrun.sqlite` |
| reldisc | `RelDiscount6h` (Nov 19 6h BTC-relative-discount idea) | 6h | `config_reldisc.json` | `user_data/logs/reldisc.log` | `user_data/tradesv3.reldisc.dryrun.sqlite` |

Stdout/stderr copies: `user_data/logs/meanrev.out`, `user_data/logs/reldisc.out`.  
PIDs: `user_data/run/meanrev.pid`, `user_data/run/reldisc.pid`, `user_data/run/watchdog.pid`.  
Watchdog log: `user_data/logs/watchdog.log`.

Both now use a **$200** dry-run wallet, `stake_currency` USD, `max_open_trades` 3, `stake_amount` `unlimited` (the wallet is split across open slots), and a pessimistic flat fee of **0.9% per leg** (Coinbase Intro taker). Limit entries are 0.5% below the signal close. Stoploss is **bot-side only** — Coinbase is not on Freqtrade's officially tested list, so `stoploss_on_exchange` is off. If a Freqtrade process freezes, an open paper stop will not fire until the bot is running again.

On 2026-11-19 (evening, Pacific Time) the same two instance names were switched from a $30.77 / 1-slot paper wallet to $200 / 3 slots. The old $30 configs and empty dry-run DBs were kept as backups and are not used by the running bots:

- `config_meanrev_30.json`, `config_reldisc_30.json`
- `user_data/tradesv3.meanrev.dryrun_30.sqlite`, `user_data/tradesv3.reldisc.dryrun_30.sqlite`

The live DBs (`tradesv3.meanrev.dryrun.sqlite` and `tradesv3.reldisc.dryrun.sqlite`) were started fresh at $200. The $30 instances had no paper trades before the switch.

API server / FreqUI and Telegram are off. If you ever enable the API, keep it on `127.0.0.1` only.

## Start / stop / check

```bash
# Start one or both (paper only)
./start_dryrun.sh            # both
./start_dryrun.sh meanrev
./start_dryrun.sh reldisc

# Stop one or both (does not touch .)
./stop_dryrun.sh
./stop_dryrun.sh meanrev

# Watchdog (restarts a dry-run instance if the process dies or its log is >15 min stale)
nohup ./watchdog.sh >> user_data/logs/watchdog.log 2>&1 &
echo $! > user_data/run/watchdog.pid
# stop_dryrun.sh also stops this watchdog

# Status
ps -p $(cat user_data/run/meanrev.pid) -o pid,rss,etime,cmd
ps -p $(cat user_data/run/reldisc.pid) -o pid,rss,etime,cmd
tail -20 user_data/logs/meanrev.log
tail -20 user_data/logs/reldisc.log
# Look for: "Dry run is enabled. All trades are simulated." and "Bot heartbeat ... state='RUNNING'"

# Trades (should be empty until a paper fill)
./.venv/bin/freqtrade show-trades \
  --db-url sqlite:///user_data/tradesv3.meanrev.dryrun.sqlite \
  --config ./config_meanrev.json
```

Activate the venv with `source ./.venv/bin/activate` if you want to run `freqtrade` commands yourself.

## Data

OHLCV lives in `user_data/data/coinbase/` (Freqtrade feather files).  
`scripts/import_existing_ohlcv.py` copies the existing CSVs from `./data` (read-only) so backtests use the same candles as `EXPERIMENTS.md`.  
`freqtrade download-data` on the `coinbase` exchange id works for 1h and 6h and was used to append candles after 2026-11-13.

```bash
./.venv/bin/freqtrade download-data \
  --config ./config_meanrev.json \
  --userdir user_data \
  -t 1h 6h --timerange 20261113- --no-parallel-download
```

## Backtests

Results and notes: `./EXPERIMENTS.md` (section "2026-11-19 — Freqtrade dry-run + engine cross-check").  
Logs: `user_data/logs/bt_*.log` and `user_data/logs/lookahead_*.log`.  
These are **backtests**, not live or paper results.

## Coinbase notes

Freqtrade lists "Coinbase Advanced" as ccxt id `coinbase` (spot). It is **available but not officially supported**. `download-data`, `list-markets`, pairlists, and dry-run startup all worked with public market data and no keys. Quirks:

- Freqtrade warns on every command that the exchange is unofficial.
- CCXT's default Coinbase fees are 0.6% maker / 1.2% taker (not the Intro 0.5% / 0.9% tier). Configs override `fee` to 0.009. Freqtrade still applies **one** fee to both legs.
- No `stoploss_on_exchange`.
- `unfilledtimeout.unit` only accepts `minutes` or `seconds`.
- A `telegram` block, even with `enabled: false`, must include `token` and `chat_id` or config validation fails.

Do not add API keys to these configs unless Owner explicitly asks to go live, and even then keep `dry_run: true` until he says otherwise.

**2026-11-23 23:02 PST: these dry-run instances were MOVED to omarchy (`~/paper-trading/freqtrade`, systemd --user units). Do not restart them on the box.**
