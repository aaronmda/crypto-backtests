# Paper trading on omarchy (PAPER / DRY-RUN ONLY)

Moved from the Grok Bot box on 2026-11-23 (~22:26 PST) so the tests run 24/7. No exchange API keys exist here; nothing can place a real order.

## Current services (since 2026-11-25 ~02:18 PST; last swap 2026-11-30 ~18:40 PST)

| Service (systemd --user) | What | Logs / DB |
|---|---|---|
| `freqtrade-wick_majors` | Freqtrade dry-run WickCatcher1h: rest a post-only buy 5% under each 1h close, TP +5%, 48h time stop; 11 majors, $200 | `freqtrade/user_data/logs/wick_majors.log`, `tradesv3.wick_majors.dryrun.sqlite` |
| `paper-daily-sma50` (since 2026-11-30 ~18:40 PST, replaced wick_alts) | custom PAPER script: daily SMA-50 long/short timing on BIP/ETP/SLP (BTC/ETH/SOL `*-20DEC30-CDE`) public candles; signal on closed UTC daily close vs SMA(50), fill at next day's open (taker 0.10% + 0.03% slip), no mid-hold rebalance, 1x, $200, stake = equity/3 at entry, public hourly funding. No account/keys/orders. | `daily_sma50/logs/daily_sma50.log`, `daily_sma50/state.json`, `daily_sma50/trades.jsonl` |
| `paper-perp-atrwick` (since 2026-11-27 01:42 PST, replaced wick_main30) | custom PAPER script: 1h ATR-scaled wick catcher long/short on Coinbase US perp-style futures (`*-20DEC30-CDE`) public candles; simulated bid/offer max(4xATR%(24),1%) from last close, TP 3xATR%, 48h time stop; $200, 3 slots, 0.10% fee + 0.03% slip, public hourly funding charged. No account/keys/orders. | `perp_atrwick/logs/perp_atrwick.log`, `perp_atrwick/state.json`, `perp_atrwick/trades.jsonl` |
| `paper-perp-atrwick-wide` (since 2026-11-27 09:29 PST, replaced paper-perp-squeeze) | same PAPER ATR-wick L/S logic as perp-atrwick but on all 24 listed `*-20DEC30-CDE` perp roots (11 majors + ZEC BNB PAXG BCH HYPE AAVE NEAR ONDO DOT ENA HBAR 1000PEPE 1000SHIB); bid/offer max(4xATR%(24),0.5%), TP 3xATR%, 24h time stop; $200, 3 slots, 0.10% fee + 0.03% slip, public hourly funding. Fills that find no free slot are tracked as unfunded "shadows" (as in the backtest). No account/keys/orders. | `perp_atrwick_wide/logs/perp_atrwick_wide.log`, `perp_atrwick_wide/state.json`, `perp_atrwick_wide/trades.jsonl` |
| `paper-healthcheck.timer` | every 3 min, restarts a service whose log/state is stale (hung) | `healthcheck.log` |

All units: `Restart=always`, `RestartSec=30`, and `safety_check.py` as ExecStartPre (refuses if `dry_run` isn't true or keys are present). Deploy bundle: `deploy_2026-11-25/` (+ `.tgz`).

**Retired 2026-11-27 09:29 PST** (stopped + disabled, files kept): `paper-perp-squeeze` (0 trades, equity $200.00 over ~55h since 2026-11-25 02:17 PST; final status in `perp_squeeze/final_status_2026-11-27.json`).

**Retired 2026-11-27 01:42 PST** (stopped + disabled, files/DB kept): `freqtrade-wick_main30` (0 fills in 47h; it only duplicated wick_majors signals at $30.77).

**Retired 2026-11-25 02:17 PST** (stopped + disabled, files/DBs kept): `paper-main` (0 trades, realized $0.00, $30.77 USD), `freqtrade-meanrev` (0 trades), `freqtrade-reldisc` (0 trades). Their old strategies' time stops never fired because `use_exit_signal` was false. Re-enable with `systemctl --user enable --now <name>`.

```bash
~/paper-trading/paperstatus.sh                     # one-call daily status
systemctl --user restart paper-daily-sma50 paper-perp-atrwick paper-perp-atrwick-wide paper-premove paper-premove-growth
systemctl --user disable --now paper-daily-sma50 paper-perp-atrwick paper-perp-atrwick-wide paper-premove paper-premove-growth
# paper trades
cd ~/paper-trading/freqtrade && for n in majors alts; do .venv/bin/freqtrade show-trades --config config_wick_$n.json --db-url sqlite:///$PWD/user_data/tradesv3.wick_$n.dryrun.sqlite --print-json; done
cat ~/paper-trading/perp_atrwick_wide/trades.jsonl; ~/paper-trading/trading/.venv/bin/python ~/paper-trading/perp_atrwick_wide/perp_atrwick_wide_paper.py status
cat ~/paper-trading/perp_atrwick/trades.jsonl; ~/paper-trading/trading/.venv/bin/python ~/paper-trading/perp_atrwick/perp_atrwick_paper.py status
~/paper-trading/trading/.venv/bin/python ~/paper-trading/daily_sma50/daily_sma50_paper.py status
```

Kill switch for the main bot's new entries: `touch ~/paper-trading/trading/bot/KILL`.
Experiment log: `trading/EXPERIMENTS.md`.

**Network note:** IPv6 on omarchy times out, so both venvs have `zz_prefer_ipv4.py`/`.pth` in site-packages making Python try IPv4 first. Delete those two files to undo.

## 2026-11-28 23:45 PST — added paper-premove (BD-4 "pre-move dip" bot), PAPER ONLY
- Dir `~/paper-trading/premove` (own venv `.venv`, Python 3.14, pandas 3.0.6, lightgbm; IPv4-first `zz_prefer_ipv4.pth` copied). Service `paper-premove.service` (systemd --user, safety_check ExecStartPre, dry_run, no keys).
- Every closed 1h bar: scores all liquid (>= $250k/day trailing 7d) online Coinbase USD pairs with a FROZEN LightGBM model (`model_d4_tp5_h48.txt`, trained on data before 2024-11-23) on 57 closed-bar features; score >= 0.931866 -> simulated post-only bid 4% under the close (3 bars), +5% maker TP, 48h time stop, NO price stop. $200, 3 slots, $66.67 fixed stake.
- Public GETs only: api.exchange.coinbase.com candles/products, data-api.binance.vision klines. State `state.json`, trades `trades.jsonl`, log `logs/premove.log`. Status: `premove/.venv/bin/python premove/premove_paper.py status`.
- Backups of healthcheck.sh / paperstatus.sh / README.md: *.bak_2026-11-28. Remove: `systemctl --user disable --now paper-premove`.

## 2026-11-30 ~18:01 PST — growth objective (Owner, Nov 30: no trade-per-day bar; grow the paper account as fast as possible). PAPER ONLY
- **Retired** `freqtrade-wick_majors` (stopped + disabled, DB/config kept; 12 bids lifetime, 1 closed fill, +$0.0451; final status `freqtrade/final_status_wick_majors_2026-11-30.json`). Re-enable: `systemctl --user enable --now freqtrade-wick_majors`.
- **Added** `paper-premove-growth` (dir `premove_growth/`, uses `premove/.venv` incl. its IPv4-first .pth; safety_check ExecStartPre; dry_run; no keys). Same frozen model and dip/TP/48h rules as `paper-premove`, but threshold 0.9183959 (Y2 93rd pct), 8 slots and COMPOUNDING stakes: each fill = 15% of (cash + open stakes at cost), cash-limited, capped at 5% of the fill bar's $ volume. Own $200 paper wallet. Status: `premove/.venv/bin/python premove_growth/premove_paper.py status`.
  BACKTEST (compound.py, fees incl.): Y2 $200 -> $1,626.53 (MTM DD 23.2%); held-out Y3 $200 -> $865.96 (MTM DD 35.5%).
- **Changed** `paper-perp-atrwick` to 2x paper leverage (config `leverage: 2.0`, `liq_frac: 0.9`; margin = cash/free slots, notional 2x; liquidation if a bar's adverse extreme hits 45% -> whole margin lost). Was flat when restarted. BACKTEST 2x (perp_lev.py): Y1 ->$343.11, Y2 ->$266.79, held-out Y3 ->$391.68, 0 liquidations, pessimistic DD 40-45%.
- Unchanged at this moment: `paper-premove` (fixed $66.67, open positions untouched), `paper-perp-atrwick-wide` (1x; 2x made Y2 worse and DD 54-69%), `freqtrade-wick_alts` (later retired the same evening — see below).
- Backups: healthcheck.sh / paperstatus.sh / README.md and perp_atrwick/{perp_atrwick_paper.py,config.json,state.json} `*.bak_2026-11-30`.

## 2026-11-30 ~18:40 PST — wick_alts replacement (Owner: "ok. keep testing"). PAPER ONLY
- **Retired** `freqtrade-wick_alts` (stopped + disabled, DB/config/logs kept; paper lifetime closed net about −$1.25). Final status snapshot: `freqtrade/final_status_wick_alts_2026-11-30.json`. Re-enable: `systemctl --user enable --now freqtrade-wick_alts`.
- **Added** `paper-daily-sma50` (dir `daily_sma50/`, uses `trading/.venv` incl. its IPv4-first `.pth`; `safety_check.py` ExecStartPre; dry_run; no keys). Frozen Y2-selected rule: long if last closed UTC daily close > SMA(50), else short, on BIP/ETP/SLP; trade at next daily open; 1x; $200; stake = equity/3; perp sim fees 0.10% + 0.03% slip + public hourly funding. First fill waits for the next UTC midnight + 60s. Status: `trading/.venv/bin/python daily_sma50/daily_sma50_paper.py status`.
  BACKTEST (labeled; Coinbase spot daily + Binance Vision 8h funding; Nov 2026 funding unpublished and treated as 0; `daytrade/engine.py` cash compounder): Y2 $200 → $274.96 (MTM DD 26.8%, resampled 1y ruin 0.0%); held-out Y3 $200 → $326.73 (MTM DD 28.7%, ruin 0.0%). Beats wick_alts compounded Y3 $233.68 (MTM DD 4.2%). Y3 daily-return corr vs paper-premove-growth = −0.108.
  Live feed is Coinbase perp daily candles + Coinbase hourly funding (same public API as the other paper perp bots) — a labeled basis difference vs the backtest.
- Unchanged: `paper-premove`, `paper-premove-growth`, `paper-perp-atrwick` (2x), `paper-perp-atrwick-wide` (1x).
- Backups: healthcheck.sh / paperstatus.sh / README.md `*.bak_2026-11-30_sma50`.

## 2026-12-04 ~17:12 PST — shared data feeds + 4 new paper bots (Owner t68u–t73u). PAPER ONLY, public data, no keys
- **Feeds** (`feeds/feed.py`, venv `feeds/.venv` with IPv4-first .pth): `paper-feed-coinbase` (Coinbase Advanced Trade public WS `candles` -> provisional 1h bars; each hour REST-finalized from Coinbase Exchange public candles = same source as the bots/backtests; + Binance Vision 1h klines aux) and `paper-feed-kraken` (Kraken WS v2 public `ohlc` 60m; bars final once the hour closes; REST OHLC backfill for new pairs / after reconnects; 8 random pairs/hour verified against REST). Store: `data/{coinbase,kraken}_1h.sqlite` (WAL; tables candles, candles_1d, aux_bn, meta), status `data/*_feed_status.json`, stale-data marker `data/*_lastbar.touch`. Reader: `feeds/feedstore.py` (read-only, no network). API calls no longer scale with bot count for bots that read the store.
- **New bots** (template `feeds/templates/dipbot.py`, each dir has its own copy + config + model): `paper-premove-tp10` (`premove_tp10/`), `paper-premove-tp8r` (`premove_tp8r/`), `paper-premove-pstop` (`premove_pstop/`), `paper-kraken-dip` (`kraken_dip/`). $200 each, 15% x 8 compounding. Status: `feeds/.venv/bin/python <dir>/dipbot.py status`. Research: box `the research workdir`.
- Existing 5 bots NOT migrated (still do their own REST pulls): Coinbase revises older hourly candles, so the store and premove's cache agree ~100% only for bars fetched within ~3 days (35% identical over the full 45-day cache). Not "identical candles", so left as-is.
- Healthcheck: feeds (status json 600s; no new final bar 8100s) and the 4 bots added. Backups `healthcheck.sh/paperstatus.sh/README.md .bak_2026-12-04_feeds`.
- Remove: `systemctl --user disable --now paper-premove-tp10 paper-premove-tp8r paper-premove-pstop paper-kraken-dip paper-feed-coinbase paper-feed-kraken`.
- 18:05 PST fix: bots now wait for meta `last_complete_bar` (written only after the feed finalizes the whole universe for that bar), not just BTC. The 4 new bots' first hour (bar 00:00 UTC signals, 01:00 fills) ran on a partly finalized bar, so their state/trades/logs were moved to `<dir>/invalid_race_2026-12-04/` and they restarted clean at 18:08 PST (first bar 2026-12-05 01:00 UTC, $200 each).
