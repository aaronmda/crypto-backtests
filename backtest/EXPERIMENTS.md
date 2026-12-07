# Paper-trading test week — experiment log (Nov 13–20, 2026)
All results below are BACKTESTS (pessimistic fill rules from backtest/engine.py: maker fills only when price trades through,
same-bar TP+SL = loss, 0.5% maker / 0.9% taker, 0.1% slippage) unless labeled PAPER. Train = first 60% of last 365d of 1h bars,
test = last 40%. Parameters are selected on train only.

## Main paper loop (PAPER)
Config: bot/config.py (1h, 10 pairs, BTC>EMA200 regime, BB(20,2.0) + RSI<25, limit -0.5%, TP 3.5%, SL 8%, 72h).
- 2026-11-13 13:33 PST: started.
- 2026-11-14 09:17 PST check: loop had silently hung since ~17:50 PST Nov 13 (stuck on an HTTP socket with no timeout,
  likely when the box restarted around 06:00). No signals, orders or fills up to the hang. Fix: added timeout=20s to the
  Coinbase RESTClient (bot/market.py, bot/broker.py) and restarted at 09:18 PST. First scan after restart: BTC regime DOWN
  (entries blocked); RSI(14) on 1h was 19–27 across all 10 pairs (deeply oversold market-wide). 0 paper trades so far.

## Experiments
### 2026-11-14 — Drop the BTC regime filter, but only buy capitulation? (backtest/exp_d2_noregime.py, exp_d2_noregime.csv)
Grid: regime on/off × RSI<{15,20,25} × BB k {2.0,2.5,3.0} × TP {2.5,3.5,5%} × SL {5,8,12%}, hold 72h, 81 configs each.
- Regime ON: 4% of configs positive on train, 67% on test, median test total +$1.54. Best-on-train (r25,k2.0,TP3.5,SL12):
  train 8 trades +$0.32, test 6 trades +$4.85 (6/6 wins) — essentially the current default (SL 12% vs 8% changes train only).
- Regime OFF: 19% positive on train but only 46% on test, median test total −$0.52. Best-on-train (r15,k3.0,TP5%):
  train 3 trades +$3.80, test 1 trade −$1.33 to −$1.97.
- Conclusion: removing the regime filter does NOT hold up out of sample; keep it. Trade-off: the bot will sit idle during
  sell-offs like the current one. Sample sizes are tiny (≤8 trades per split), so none of this is statistically strong.

## Main paper loop (PAPER) — 2026-11-15 09:20 PST check
- Loop alive (pid 104975, state file updating every ~30s). Process start time shows 06:31 PST Nov 15 with no new "starting"
  log line, so it appears to have been carried over a box restart (uptime ~6h) rather than restarted by the code.
- Last 24h: 0 signals, 0 orders, 0 fills, realized P&L $0.00, paper balance $30.77. BTC regime still DOWN at last scan
  (16:08 UTC); 1h RSI recovered to 40–50 across pairs, so no oversold setups anyway.
- Errors: one 20s read timeout (DOGE, 21:21 PST Nov 14) and two Coinbase 429 rate-limit hits (ADA, 22:00 and 00:00 PST).
  All were caught and the loop continued; only that pair's scan for that bar was skipped. Not worth changing yet.

### 2026-11-15 — 6h bars over ~3 years (backtest/exp_d3_6h.py, exp_d3_6h.csv)
Why: 1h/365d tests have ≤8 trades per split; 6h data goes back to Nov 2023, so more history.
Train 2023-12-30..2025-08-30, test 2025-08-31..2026-11-13. Per-pair independent sims, $30.77 per trade, same fill rules.
- Family A, mean reversion on 6h (BB(20,k∈{2.0,2.5}) + RSI<{25,30}, BTC>EMA{50,200} on 6h, TP 4/6/10%, SL 6/10%,
  hold 12/28 bars): almost never fires (≤2 train trades across all 10 pairs); 0% of 96 configs positive on train.
  Dead end: on 6h, deep oversold readings rarely coincide with a BTC uptrend.
- Family B, Donchian breakout on 6h (close > prior 20/40-bar high, BTC regime, taker entry, TP 6/10/15%, SL 4/6/10%,
  hold 20/40 bars): 0 of 72 configs positive on train OR test. Best-on-train lost −$58 train / −$73 test over
  hundreds of trades (avg ≈ −$0.16 to −$0.55 per trade). With 0.9% taker in + exits, simple breakouts can't overcome fees.
- Conclusion: neither beats the current 1h default. Keep the main loop as is. Next ideas: maker-only entries for breakout
  (pullback limit after breakout), and 15m-bar mean reversion with the regime filter.

## Main paper loop (PAPER) — 2026-11-16 09:15 PST check
- Loop had HUNG again: process alive but state file last written 07:52 PST (should update every 30s); stuck in a socket
  poll on an ESTABLISHED Coinbase connection despite the 20s timeout. Box uptime 6.6h; process start time showed
  05:55 PST, so it again looks like it was carried across a box restart/suspend and the socket never recovered.
  Missed ~83 min of scanning. Killed and restarted at 09:15 PST.
- Fix: added bot/watchdog.sh (running in background) — every 2 min, restarts the loop if the process is gone or the
  state file is >10 min stale; restarts are logged to bot/logs/watchdog.log. Note: paper_loop.out was reset on
  restart; full history remains in bot/bot.log / events_paper.jsonl.
- Last 24h: 0 signals, 0 orders, 0 fills, realized P&L $0.00, paper balance $30.77, n_trades 0. BTC regime DOWN at last
  scan (15:51 UTC); 1h RSI 49–60 across pairs (no oversold setups). Errors: 4 DOGE 20s read timeouts, all caught.

### 2026-11-16 — 15m-bar mean reversion with regime filter (backtest/exp_d4_15m.py, exp_d4_15m.csv)
15m data ≈ 1 year: train 2025-11-22..2026-06-20, test 2026-06-21..2026-11-13. Regime = BTC 15m close > EMA800.
Grid: regime on/off × RSI<{15,20,25} × BB k {2,2.5,3} × limit offset {0,0.5%} × TP {2,3.5%} × SL {4,8%} × hold {24h,72h};
per-pair independent sims at $30.77, summed across 10 pairs.
- Regime ON: 7% of 144 configs positive on train, 38% on test, median test total −$1.66. Best-on-train
  (r15,k3,d0,TP3.5,SL8) had only 2 train trades (+$1.54); test 8 trades: −$0.60 (24h hold) / +$3.19 (72h hold).
- Regime OFF: 0% positive on train, 6% on test, median test −$16.59 (many trades, fees eat the small wins).
- Conclusion: 15m does not beat the 1h default; samples tiny and results unstable. Regime filter again essential.
  Not starting a 15m variant loop. Remaining idea: maker-only pullback entry after breakout.

## Main paper loop (PAPER) — 2026-11-17 09:21 PST check
- Loop alive (pid 259990). On arrival the state file was ~73 min stale (last write 08:08 PST); box uptime 7.4h and
  the process/watchdog start times look like a box suspend/resume. Within ~2.5 min the loop resumed on its own
  (state written 09:24 PST, scans current) — no restart needed. Watchdog restarted the loop twice overnight
  (03:00 PST, state_age 41015s ≈ 11.4h; 03:36 PST, state_age 892s), consistent with box suspends.
- Last 24h: 0 signals, 0 orders, 0 fills, realized P&L $0.00, paper balance $30.77, n_trades 0. BTC regime DOWN at
  last scan (17:22 UTC); 1h RSI 37–47 across pairs (no oversold setups). No new DATA_ERRORs since 2026-11-16 07:51.

### 2026-11-17 — maker-only pullback entry after breakout (backtest/exp_d5_pullback.py, exp_d5_pullback.csv)
Signal: close > prior N-bar high (N 20/48) with BTC regime (1h: EMA200; 6h: EMA50). Entry: post-only limit at the
breakout level × (1−d), d∈{0,0.5%,1%}, wait W∈{6,12} bars for a trade-through fill. TP 2/3.5/6%, SL 4/8%,
hold 24/72 bars. Same engine.simulate pessimistic rules, per-pair at $30.77, train 60% / test 40%.
- 1h (train 2025-10-18..2026-06-07, test 2026-06-07..2026-11-13): 0 of 144 configs positive on train or test;
  median test total −$106. Best-on-train still −$107 train / −$80 test (≈ −$0.35/trade).
- 6h (train 2023-11-22..2025-08-30, test 2025-08-31..2026-11-13): 1% of configs positive on train (best +$3.10
  over 369 trades), 0% on test; best-on-train lost −$45 on test (145 trades, −$0.31/trade).
- Conclusion: dead end. Even with maker entries, buying breakout retests loses after fees — retests that fill
  tend to keep falling (adverse selection). Keep the main 1h mean-reversion default; no variant loop started.

## Main paper loop (PAPER) — 2026-11-18 09:21 PST check
- Loop alive (pid 259990), state file current (written 09:20 PST); watchdog running, no new watchdog restarts since
  2026-11-17 03:36. Box uptime 8.0h.
- Last 24h: 0 signals, 0 orders, 0 fills, realized P&L $0.00, paper balance $30.77, n_trades 0. BTC regime DOWN at
  last scan (17:20 UTC). 1h RSI: BTC 26.9, ETH 26.3 (close to the <25 entry but regime filter blocks buys), others
  33–43. Errors: 2 DOGE 20s read timeouts (08:21, 09:20 PST), caught; DOGE missing from the last scan.

### 2026-11-18 — daily-bar trend following (backtest/exp_d6_daily.py, exp_d6_daily.csv)
Daily bars resampled from 6h (train 2024-01-09..2025-08-30, test 2025-08-31..2026-11-13; BTC fell 36.9% over test).
Signals: close > prior N-day high (N 20/55) or EMA20/EMA50 golden cross; BTC daily > EMA50 regime on/off; maker limit
at close×(1−d), d∈{0,1%}, 2-bar wait; TP 8/15/25%, SL 6/12%, hold 10/30 days. Per-pair $30.77 sims summed over 10 pairs.
- Breakout: ~50–56% of configs positive on train, 0–2% on test; median test −$41 to −$45. Best-on-train
  (N20, d1%, TP25, SL12, 30d) +$122.66 train (124 trades) → −$91.86 test (54 trades, −$1.70/trade).
- Golden cross: 100% of configs positive on train, 0% on test; median test −$32 to −$37.
- Conclusion: trend following only worked in the 2024–25 bull run and lost everywhere in the 2025–26 decline;
  the BTC regime filter did not save it on daily bars. Not deployable now; no variant loop started.

## Main paper loop (PAPER) — 2026-11-19 09:21 PST check
- Loop was NOT running on arrival. Box uptime was 5 min (fresh boot); all log/state files last written 2026-11-18
  ~11:28 PST (state last_scan 19:24 UTC = 11:24 PST), and the .venv folder was gone, so the box appears to have been
  reset/restored, killing the loop and the watchdog. Downtime ≈ 22h (11:24 PST Nov 18 → 09:21 PST Nov 19).
- Fix: recreated .venv (python3 -m venv --system-site-packages, pip install coinbase-advanced-py), restarted the
  paper loop (pid 9515) and watchdog (pid 9514). First scan 17:21 UTC OK; paper balance $30.77, n_trades 0.
- Missed trades check: BTC 1h close was below its EMA200 (computed from the last 300 1h candles) on all 24 of the
  last 24 bars, so the regime filter would have blocked any buy during the outage — no trades were missed.
- Last 24h of logs: 0 signals, 0 orders, 0 fills, realized P&L $0.00. Last scan RSI: XLM 28.4, others 38–45.

### 2026-11-19 — relative-value mean reversion vs BTC (backtest/exp_d7_relative.py, exp_d7_relative.csv)
Signal: z-score of log(alt/BTC) over L bars < −z (alt unusually cheap vs BTC), optional BTC regime (1h EMA200 / 6h
EMA50). Maker limit close×(1−d), 4-bar wait; TP 2/3.5/6%, SL 4/8%, hold 24/72 bars. 9 alts (BTC excluded), per-pair
$30.77 sims summed, same pessimistic engine, train 60% / test 40%. 576 configs.
- 1h: regime on 1% train>0 / 12% test>0 (median test −$17.07); regime off 0% / 1% (median −$33.15). Dead end.
- 6h regime off: 3% / 3%, median test −$61.55. Dead end.
- 6h regime ON: 35% train>0, 27% test>0, 16% both, median test −$3.70. Best-on-train (L168, z2.5, d0.5%, TP6%,
  SL8%, hold 72 bars = 18 days): +$41.22 train (49 trades) → +$11.77 test (21 trades, 76% win, +$0.56/trade).
  Neighborhood at L168/TP6/SL8: 7 of 8 hold/d/z variants with hold 72 were positive on test; L48 mostly negative.
- Caveats: only ~21 test trades; per-pair sums assume 9 separate $30.77 slots (real account = one position);
  test window had BTC −36.9% so the regime filter kept it mostly in cash.
- Conclusion: the first idea all week that held up out-of-sample at all, but sample is too small to trust. Not
  starting a variant loop with 1 day left (6h signals are rare and the regime is currently down). Candidate for a
  longer paper test after this week.

## 2026-11-19 — Freqtrade dry-run + engine cross-check (BACKTESTS + PAPER setup)
All dollar figures in this section are BACKTESTS unless labeled PAPER. Freqtrade 2026.10 was installed in `./.venv` (GPL-3.0, separate program). Dry-run only: `dry_run: true`, no API keys, no real orders. The existing paper bot in `.` was not modified, restarted, or stopped.

### Coinbase in Freqtrade
The ccxt id `coinbase` (Coinbase Advanced, spot) loads markets, downloads 1h and 6h OHLCV, and starts in dry-run on public data. Freqtrade warns on every command that this exchange is available but **not officially supported**. Stoploss is bot-side only (`stoploss_on_exchange` is off). CCXT's default Coinbase fees are 0.6% maker / 1.2% taker; configs override `fee` to 0.009 (Intro taker). Freqtrade applies that single fee to both legs, so limit entry/TP legs are more pessimistic than our engine (0.5% maker / 0.9% taker). Other fill-rule differences vs `backtest/engine.py`: Freqtrade does not use our "low must trade strictly through the limit" rule, and same-bar TP+SL handling may differ.

### PAPER dry-run processes (started 2026-11-19, Pacific Time)
Started alongside the existing paper loop (that loop's pids were still 20487 / watchdog 9514 at start and were not touched).
- meanrev: `MeanRevBBRsi`, 1h, config `./config_meanrev.json`, log `user_data/logs/meanrev.log`, db `user_data/tradesv3.meanrev.dryrun.sqlite`. First heartbeat 17:05:50 PST, then 17:06:50 PST, state RUNNING, "Dry run is enabled." RSS about 331 MiB.
- reldisc: `RelDiscount6h`, 6h, config `./config_reldisc.json`, log `user_data/logs/reldisc.log`, db `user_data/tradesv3.reldisc.dryrun.sqlite`. First heartbeat 17:07:34 PST, state RUNNING, dry-run on. RSS about 331 MiB.
- freqtrade watchdog: `./watchdog.sh` (pid file `user_data/run/watchdog.pid`). How to start/stop/check: `./README.md`.
- Both wallets start at $30.77, one open trade max, API/UI off. After both were up, box memory still had about 6.3 GiB available.

### BACKTEST — MeanRevBBRsi vs our mid(r25,k2.0,d0.5%,TP 3.5%,SL 8%,hold 72) engine
Same candles as `./data/*_3600.csv` (imported, then appended after 2026-11-13). Freqtrade fee 0.9%/0.9%. `minimal_roi` was set to 0.01654 so the after-fee exit targets a **+3.5% price** move, not 3.5% net. Stop is price-based at −8% of fill.

Our engine (`candidate_report_010.txt`, last 365d of 1h, one position at a time):
- train 2025-11-22..2026-06-20: 8 trades, 62.5% win, total −$1.40
- test 2026-06-20..2026-11-13: 6 trades, 100% win, total +$4.85, avg +$0.809
- full 2025-11-22..2026-11-13: 14 trades, 78.6% win, total +$3.23

Freqtrade MeanRevBBRsi (`max_open_trades` 1, starting $30.77):
- train 2025-11-22..2026-06-20: 7 trades (5 ROI, 2 stop), total −$3.459, final $27.311
- test 2026-06-20..2026-11-14: 6 trades (6 ROI, 100% win), total +$3.205, final $33.975
- 365d window 2025-11-13..2026-11-14: 13 trades (11 ROI, 2 stop, 84.6% win), total −$0.615, final $30.155; 5 entry timeouts, 13 rejected entry signals

Trade counts are close (7/6/13 vs 8/6/14). Freqtrade PnL is worse by roughly $2–$4, which is the expected direction of charging 0.9% on maker legs instead of 0.5%. Qualitatively the same story: losing train, all-win test, small sample.

`lookahead-analysis` (13 signals): 1 biased entry flagged on AVAX/USD around 2026-01-16 19:00–2026-01-17 14:00 UTC, 0 biased exits, no biased indicators. The flag also appeared when limit orders were forced to market. Likely the lowest-RSI pair picker in `confirm_trade_entry` (it reads other pairs' analyzed frames). Not treated as a confirmed indicator leak; noted as a Freqtrade warning.

### BACKTEST — RelDiscount6h vs exp_d7 (L=168, z=2.5, d=0.5%, TP 6%, SL 8%, hold 72 bars of 6h, BTC 6h > EMA50)
Same candles as `./data/*_21600.csv`. Freqtrade fee 0.9%/0.9%. `minimal_roi` 0.04109 targets a **+6% price** move after that fee. Freqtrade's first usable bar is 2023-12-30 (startup_candle_count 200).

Our engine (per-pair independent $30.77 sims, summed across 9 alts — **not** a single $30 account):
- train: 49 trades, +$41.22
- test 2025-08-31..2026-11-13: 21 trades, 76% win, +$11.77, +$0.56/trade

Freqtrade, **1 slot** (matches the real $30 account, `max_open_trades` 1, wallet $30.77):
- train 2023-12-30..2025-08-31: 30 trades, 80% win (24 ROI, 6 stop), total +$13.320, final $44.09
- test 2025-08-31..2026-11-14: 10 trades, 70% win (7 ROI, 3 stop), total −$0.692, final $30.078
- full 2023-12-30..2026-11-14: 40 trades, 77.5% win (31 ROI, 9 stop), total +$12.341, final $43.111

Freqtrade, **9 overlapping slots on the test window** (to compare to the per-pair sum; still not identical, because Freqtrade uses one shared wallet):
- wallet $30.77, max_open_trades 9: 21 trades, 81% win, total +$1.057 (stake is split across the small wallet)
- wallet $276.93 (9 × $30.77) and stake $30.77, max_open_trades 9: 21 trades, 81% win, total +$9.695, avg about +$0.46/trade

The 21-trade test count matches our engine. Win rate 81% vs 76%. The +$9.695 vs +$11.77 gap is consistent with Freqtrade's flatter 0.9% fee. The important practical result: **on a single $30 slot, the same test window is −$0.692**, not +$11.77. That is a backtest, not a reason to change the paper plan by itself, but it is the number that matches how the dry-run is actually configured.

`lookahead-analysis` on 40 signals: no bias detected (0 biased entries, 0 biased exits, no biased indicators).

### How to operate
See `./README.md`. Do not put Coinbase API keys in these configs or set `dry_run` to false without an explicit go-ahead to trade live.

## 2026-11-19 evening — $200 wallet backtests + dry-run switch (BACKTESTS + PAPER)

All dollar figures in this section are **BACKTESTS** unless labeled PAPER. Same Freqtrade 2026.10 install, same candles, fee 0.9%/0.9%, `stake_amount` unlimited. Compared to the $30.77 one-slot runs in the section above. Paper only: `dry_run` stayed true, no API keys, no real orders, and the existing paper bot in `.` was not modified, restarted, or stopped.

Owner asked to try a $200 start, then said "just do it at 200." The two existing Freqtrade dry-run instances were switched to a $200 wallet rather than run in parallel with the $30 ones.

### BACKTEST — does $200 help?
With a percentage fee, raising the wallet and keeping `max_open_trades` at 1 scales profit and loss almost in proportion (200 / 30.77 ≈ 6.50). Trade counts, win rates, and drawdown *percent* stay the same. The useful change is being able to hold more than one trade at a time without each stake shrinking to a few dollars, which cuts rejected overlapping signals and usually reduces max drawdown %. Backtests did not flag Coinbase minimum-size rejections at these stakes; $200 split across 3 slots is about $65–$82 average stake, and across 5 slots about $39–$46.

`max_open_trades` 3 was chosen for the paper switch: it had the best (or tied-best) net dollar and percent results on the MeanRev 365d window and on both RelDiscount windows. 5 slots took a few more trades and had a smaller drawdown %, but smaller per-trade stakes reduced total profit. On the short all-win MeanRev test window, 1 full-size slot made more dollars than 3 or 5; that is a 6–8 trade sample and was not used as the deciding window.

#### MeanRevBBRsi, 365d window 2025-11-13..2026-11-14
- $30.77, 1 slot (prior): 13 trades, 11/2 (84.6% win), −$0.615 (−2.00%), max DD $5.21 (16.93%), wallet DD $6.092 (19.66%); 13 rejected, 5 entry timeouts
- $200, 1 slot: 13 trades, 11/2 (84.6%), −$3.984 (−1.99%), max DD $33.863 (16.93%), wallet DD $39.597 (19.66%); 13 rejected, 5 entry timeouts. Almost 6.5× the $30 dollar PnL and DD, same %.
- $200, 3 slots: 16 trades, 14/2 (87.5%), +$2.448 (+1.22%), max DD $11.564 (5.78%), wallet DD $13.669 (6.82%); 0 rejected, 6 entry timeouts
- $200, 5 slots: 16 trades, 14/2 (87.5%), +$1.528 (+0.76%), max DD $6.971 (3.49%), wallet DD $8.258 (4.12%); 0 rejected, 6 entry timeouts

#### MeanRevBBRsi, test window 2026-06-20..2026-11-14
- $30.77, 1 slot (prior): 6 trades, 6/0 (100% win), +$3.205
- $200, 1 slot: 6 trades, 6/0 (100%), +$20.844 (+10.42%), closed-trade DD $0, wallet DD $9.181 (4.28%); 7 rejected, 3 entry timeouts
- $200, 3 slots: 8 trades, 8/0 (100%), +$8.998 (+4.50%), closed-trade DD $0, wallet DD $2.978 (1.43%); 0 rejected, 3 entry timeouts
- $200, 5 slots: 8 trades, 8/0 (100%), +$5.359 (+2.68%), closed-trade DD $0, wallet DD $1.769 (0.87%); 0 rejected, 3 entry timeouts

#### RelDiscount6h, test window 2025-08-31..2026-11-14
This is the window whose $30 one-slot result was −$0.692 (vs +$11.77 when the engine summed independent per-pair $30.77 sims).
- $30.77, 1 slot (prior): 10 trades, 7/3 (70% win), −$0.692 (−2.25%)
- $200, 1 slot: 10 trades, 7/3 (70%), −$4.475 (−2.24%), max DD $36.832 (18.42%), wallet DD $38.100 (18.35%); 71 rejected, 3 entry timeouts. Again ~6.5× the dollar loss, same %.
- $200, 3 slots: 20 trades, 16/4 (80%), +$17.464 (+8.73%), max DD $18.936 (9.47%); 12 rejected, 4 entry timeouts
- $200, 5 slots: 21 trades, 17/4 (81%), +$12.290 (+6.15%), max DD $11.462 (5.73%); 0 rejected, 2 entry timeouts

The 21-trade / 81% win figure at 5 slots matches the earlier 9-slot test count. One slot was leaving most overlapping signals on the table (71 rejected). Extra slots, not the larger wallet by itself, are what flipped this window from a loss to a gain in the backtest.

#### RelDiscount6h, full window 2023-12-30..2026-11-14
- $30.77, 1 slot (prior): 40 trades, 31/9 (77.5% win), +$12.341
- $200, 1 slot: 40 trades, 31/9 (77.5%), +$80.201 (+40.10%), max DD $64.966 (21.74%), wallet DD $78.981 (25.25%); 151 rejected, 5 entry timeouts
- $200, 3 slots: 70 trades, 58/12 (82.9%), +$95.686 (+47.84%), max DD $25.752 (9.47%), wallet DD $29.284 (10.63%); 22 rejected, 7 entry timeouts
- $200, 5 slots: 74 trades, 62/12 (83.8%), +$62.408 (+31.20%), max DD $14.160 (5.73%), wallet DD $15.990 (6.42%); 0 rejected, 5 entry timeouts

Backtest result zips: `user_data/backtest_results/backtest-result-2026-11-20_03-01-22.zip` through `_03-02-10.zip` (notes field `wallet200 mot{1,3,5} ...`). These are still backtests, not a live or paper edge.

### PAPER dry-run switch (2026-11-19, Pacific Time)
The $30.77 / 1-slot instances (old pids 33715 and 36033) were stopped cleanly at about 19:04 PST. They had **0 paper trades** each. Configs and DBs were copied to:
- `./config_meanrev_30.json`, `config_reldisc_30.json` (still `dry_run` true, wallet 30.77, max_open_trades 1)
- `user_data/tradesv3.meanrev.dryrun_30.sqlite`, `tradesv3.reldisc.dryrun_30.sqlite`

Live configs were then set to `dry_run_wallet` 200 and `max_open_trades` 3 (`dry_run` still true, API keys still empty, fee still 0.009, `stake_amount` still unlimited). Fresh DBs were created at the original paths. Instances were started with `./start_dryrun.sh` (safety check passed). The freqtrade watchdog was restarted; it still watches the same two names and configs, so `watchdog.sh` itself did not need a logic change.

- meanrev: pid 120963, `MeanRevBBRsi`, 1h, `config_meanrev.json`, first new heartbeat 19:05:19 PST, state RUNNING, "Dry run is enabled." RSS about 331 MiB.
- reldisc: pid 120965, `RelDiscount6h`, 6h, `config_reldisc.json`, first new heartbeat 19:05:49 PST, state RUNNING, dry-run on. RSS about 330 MiB.
- freqtrade watchdog: pid 120969.
- Main paper bot left alone: `.` pids still 20487 (run_bot.py) and 9514 (bot/watchdog.sh).
- Box memory after restart: about 6.6 GiB available (16 GiB total). No problem staying above ~2 GiB, because this replaced the $30 processes rather than adding new ones.

How to operate is still `./README.md`. Do not put Coinbase API keys in these configs or set `dry_run` to false without an explicit go-ahead to trade live.

## Main paper loop + Freqtrade (PAPER) — 2026-11-20 09:13 PST check (Week 1 end)
- All running: main loop run_bot.py (pid 196729) + bot/watchdog.sh (pid 9514); Freqtrade meanrev (pid 120963) and
  reldisc (pid 120965), both heartbeat state RUNNING, dry-run, + freqtrade watchdog (pid 120969, no restarts logged).
- Main watchdog restarted the loop twice overnight: 21:37 PST Nov 19 (state_age 2565s) and 03:25 PST Nov 20
  (state_age 20802s ≈ 5.8h stale). Box uptime 5h22m at check, so this looks like another box suspend/reboot;
  the last bot.log traceback before those was a Coinbase 429 rate-limit error. No restart needed by me.
- Last 24h: main loop 0 signals / 0 orders / 0 fills, realized $0.00, paper balance $30.77, n_trades 0.
  Freqtrade meanrev and reldisc: 0 trades, 0 orders each since the $200 switch (19:04 PST Nov 19).
- Last main scan (17:00 UTC): BTC regime DOWN. 1h RSI: SUI 21.9, DOGE 22.6, ADA 23.5, ETH 24.3 (below the <25 entry),
  XRP 25.6, LINK 27.6, BTC 27.7, AVAX 28.4, XLM 30.4, SOL 34.2. The regime filter blocked all buys.
- One DOGE 20s read timeout at 08:12 PST, caught.

### 2026-11-20 — year-by-year stability of RelDiscount6h (backtest/exp_d8_reldisc_folds.py, exp_d8_reldisc_folds.csv)
No parameter selection: fixed exp_d7 family (6h, BTC 6h > EMA50, L168, TP 6%, SL 8%, hold 72 bars, 4-bar maker wait),
z ∈ {2.0,2.5,3.0} × d ∈ {0,0.5%}, run separately on three ~1-year folds. Per-pair $30.77 sims summed over 9 alts
(NOT one account). 6h data ends 2026-11-13 18:00 UTC.
Folds: F1 2023-11..2024-11-13 (BTC +135.8%, regime up 60.4% of bars), F2 2024-11-14..2025-11-13 (BTC +14.6%, 54.8%),
F3 2025-11-14..2026-11-13 (BTC −29.9%, 44.2%).
- Chosen z2.5 d0.5%: F1 38 trades +$32.87 (84.2% win), F2 13 trades +$1.73 (69.2%), F3 19 trades +$17.97 (84.2%).
- z2.5 d0: +$30.91 / +$0.21 / +$16.57. z2.0: positive F1 and F3 but negative F2 (−$11.15 / −$9.89).
  z3.0: few trades (2–13), mixed (−$2.31 F1, ~0 F2, +$12.3 F3).
- Per-pair (z2.5 d0.5%): no single pair drives it; F3 had 8 of 9 pairs positive (ETH −$2.88), F2 was weak
  (5 positive, 3 negative, 1 no trades).
- Conclusion: z=2.5 stayed positive in every year, including the down year, but F2 was roughly flat and samples are
  small (13–38 trades per fold). Supports keeping RelDiscount6h in paper testing; does not prove an edge. These are BACKTESTS.


## Main paper loop + Freqtrade (PAPER) — 2026-11-21 09:20 PST check
- All running, no restart needed: main run_bot.py (pid 196729) + bot/watchdog.sh (pid 9514); Freqtrade meanrev (pid 120963)
  and reldisc (pid 120965), heartbeat RUNNING, dry-run, + freqtrade watchdog (pid 120969, watchdog.log empty = no restarts).
- Gap: the box appears to have been suspended from about 09:20 PST Nov 20 to 09:20 PST Nov 21 (uptime 5h29m at check, but
  meanrev.log, reldisc.log and bot state all jump straight from ~09:20 Nov 20 to 09:20-09:21 Nov 21). All processes resumed on
  their own. So there is effectively no paper coverage for that ~24h.
- Activity: main loop 0 signals / 0 orders / 0 fills, n_trades 0, realized $0.00, paper balance $30.77.
  Freqtrade meanrev and reldisc: no trade or order log lines since the $200 switch (sqlite3 CLI not installed; checked via logs).
- Last main scan (17:20 UTC Nov 21): BTC regime DOWN; 1h RSI 51-58 on all 10 pairs (no oversold), so no entries anyway.

### 2026-11-21 — exit sensitivity of RelDiscount6h (backtest/exp_d9_reldisc_exits.py, exp_d9_reldisc_exits.csv)
Fixed entry (z=2.5, d=0.5%, L=168, BTC 6h > EMA50, 4-bar maker wait); grid TP {4,6,8%} x SL {6,8,12%} x hold {36,72} bars,
same three ~1-year folds and per-pair $30.77 sims summed over 9 alts as exp_d8. Robustness check, no re-selection.
- 13 of 18 exit combos were positive in all 3 folds. Every SL 12% combo except TP8/hold36 lost money in F2; SL 6-8% stayed positive.
- Current paper setting TP 6% / SL 8% / hold 72: F1 +$32.87, F2 +$1.73, F3 +$17.97 (sum +$52.57), the highest sum in the grid.
  Neighbours: TP6/SL6/72 +$46.78; TP8/SL8/72 +$41.68; TP4/SL8/72 +$30.65.
- Conclusion: the result is not knife-edge on exits; keep the current exits. F2 remains weak (~$1-4) for every combo. BACKTESTS only.


## Main paper loop + Freqtrade (PAPER) — 2026-11-22 09:17 PST check
- All running, no restart needed: main run_bot.py (pid 196729) + bot/watchdog.sh (pid 9514); Freqtrade meanrev (pid 120963) and
  reldisc (pid 120965) heartbeat RUNNING in dry-run, + freqtrade watchdog (pid 120969). Main watchdog last restart 2026-11-20 03:25.
- Box suspended again: meanrev.log heartbeats jump 2026-11-21 09:27:36 -> 2026-11-22 09:17:44; bot state file also last written
  09:27 Nov 21. Heartbeat gaps >10 min since the $200 switch: Nov 19 20:54->21:36, Nov 19 21:39->Nov 20 03:25,
  Nov 20 03:27->08:11, Nov 20 09:20->Nov 21 09:20, Nov 21 09:27->Nov 22 09:17. So since ~09:20 Nov 20 the loops have only run for
  a few minutes per day (when this routine wakes the box). Live paper results are not meaningful under these conditions.
  Raised with Owner as a decision (where to run the paper test / whether to switch to daily replay of missed bars).
- Activity: main loop 0 signals / 0 orders / 0 fills, n_trades 0, realized $0.00, paper balance $30.77.
  Freqtrade meanrev and reldisc: no entry/exit/order log lines.
- Last main scan (17:17 UTC Nov 22): BTC regime DOWN; 1h RSI 50.3-66.0 on all 10 pairs (no oversold). No new backtest today.

## Main paper loop + Freqtrade (PAPER) — 2026-11-23 09:15 PST check
- Box suspended again (~09:27 Nov 22 -> 09:15 Nov 23; uptime 5h44m). Main bot/watchdog.sh restarted run_bot.py at 09:15:35
  (old pid 196729, state_age 85848s = stale after suspend); new pid 247984 started cleanly in paper mode. Freqtrade meanrev
  (pid 120963), reldisc (pid 120965) and freqtrade watchdog (pid 120969) still running, dry-run.
- Activity: main loop 0 signals / 0 orders / 0 fills, n_trades 0, realized $0.00, paper balance $30.77. Freqtrade: 0 trades.
- Last main scan (17:15 UTC Nov 23): BTC regime DOWN; 1h RSI 57.5-74.4 on all 10 pairs (no oversold).
- Missed-window check (BACKTEST replay, not live paper): downloaded Coinbase 1h/6h candles to 2026-11-23 16:00 UTC and ran
  freqtrade backtesting --timerange 20261120-20261124 for MeanRevBBRsi and RelDiscount6h ($200, 3 slots, fee 0.009):
  both "No trades made" (logs user_data/logs/bt_replay_{meanrev,reldisc}_20261123.log). So the box suspensions did not cost
  any trades Nov 20-23 under either rule set. Owner's decision on where/how to run the test (asked Nov 22) is still pending.

## Moved PAPER loops to omarchy (Owner's Linux PC) — 2026-11-23 ~22:26 PST
- Why: the box suspends between daily checks, so the loops were only awake minutes per day. Owner asked (Nov 23) to run them 24/7 on his Linux PC.
- Box copies stopped at 22:25:58 PST Nov 23: main run_bot.py (pid 247984) + bot/watchdog.sh (pid 9514), Freqtrade meanrev (120963),
  reldisc (120965) and freqtrade watchdog (120969). Box files kept as a backup; do NOT restart them (same paper accounts would run twice).
- New home: omarchy:~/paper-trading/{trading,freqtrade}. State, logs, EXPERIMENTS.md and dry-run SQLite DBs (WAL checkpointed,
  0 trades each) carried over, so history continues: main $30.77 paper, Freqtrade $200 / 3 slots each, all 0 trades.
- Runs as systemd --user services with Restart=always/RestartSec=30: paper-main, freqtrade-meanrev, freqtrade-reldisc, plus
  paper-healthcheck.timer (every 3 min; restarts a service whose state/log is stale >10/15 min, replacing the old watchdogs' hang check).
  Each unit runs safety_check.py first and refuses to start if dry_run is not true or API keys are present. Linger enabled for the service user.
- Python 3.13.18 venvs via uv; freqtrade 2026.10, ccxt 4.5.93 (same pins as the box). Still PAPER/DRY-RUN only.
- UPDATE 22:32 PST Nov 23: omarchy went offline (looks like it suspended) before the state copy + service start, so the move is NOT
  finished. Box copies restarted (main loop + watchdog, both Freqtrade dry-runs + watchdog). omarchy has code, venvs and units installed
  but nothing enabled or running there. To finish: run the research workdir on the box, copy bundle2.tgz to
  omarchy ~/paper-trading/, then on omarchy: tar xzf ~/paper-trading/bundle2.tgz -C ~/paper-trading setup_phase2.sh && bash ~/paper-trading/setup_phase2.sh
- DONE 23:02-23:07 PST Nov 23: box copies stopped 23:02:18 PST (both dry-run DBs 0 trades, main $30.77); state copied to omarchy and
  paper-main / freqtrade-meanrev / freqtrade-reldisc / paper-healthcheck.timer enabled + running there (systemd --user, Linger=yes).
  Freqtrade first hung on omarchy's broken IPv6; fixed with an IPv4-first shim in both omarchy venvs (zz_prefer_ipv4.py/.pth), restarted
  23:06:03 PST, heartbeats OK. omarchy is the live copy now; box copies stay stopped (backup only).

## Main paper loop + Freqtrade (PAPER, on omarchy) — 2026-11-24 09:16 PST check
- All 4 units active (paper-main, freqtrade-meanrev, freqtrade-reldisc, paper-healthcheck.timer), NRestarts=0 each, healthcheck.log empty.
  Freqtrade heartbeats RUNNING at 09:15-09:16 PST. Only suspend in last 24h: Nov 23 22:21 PST (before the move finished); none since.
- Activity: main loop 0 signals / 0 orders / 0 fills, realized $0.00, paper $30.77. Freqtrade meanrev and reldisc: 0 trades each (show-trades).
- Last main scan (17:00 UTC Nov 24): BTC regime DOWN (blocks entries); 1h RSI 28.9-38.5 on all 10 pairs (XLM 28.9 most oversold).

### 2026-11-24 — ENTRY sensitivity of RelDiscount6h (backtest/exp_d12_reldisc_entries.py, exp_d12_reldisc_entries.csv)
Fixed paper exits (TP 6% / SL 8% / hold 72), BTC 6h>EMA50, 4-bar maker wait; grid z {2.0,2.5,3.0} x d {0.25,0.5,1.0%} x L {84,168,336};
same 3 folds / per-pair $30.77 sims over 9 alts. Robustness check, no re-selection.
- Only 5 of 27 combos positive in all 3 folds: z2.5/L168 with d 0.25% (+$51.19 sum) and d 0.5% (+$52.57, current paper setting),
  plus three z3.0/L336 combos (+$9-15, only 6-10 trades total = too few to trust).
- d (limit discount) barely matters. L and z matter a lot: z2.5 with L84 (sum ~+$21) or L336 (sum ~-$8) both lose in F2;
  every z2.0 combo loses in F2 (-$10 to -$33).
- Conclusion: unlike the exits (exp_d9), the ENTRY is knife-edge: the current setting is the single best cell and its neighbours
  in z/L fail F2. That is a sign of overfitting risk; treat the RelDiscount backtest edge as fragile. Keep paper testing as-is. BACKTESTS only.

## 2026-11-25 — broad strategy search (BACKTESTS) -> see ./EXPERIMENTS.md
Summary: on Coinbase US spot at Intro fees, 1 of 102 strategy/timeframe cells survived held-out (1h WickCatcher). Current MeanRev
replica lost 2 of 3 years; RelDiscount replica +78/-6/+34; both trade on <6% of days. Both Freqtrade strategies have an inactive
time stop (use_exit_signal=False). Proposed replacements in ./deploy_2026-11-25 (not deployed).
