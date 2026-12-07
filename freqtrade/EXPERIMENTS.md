# Strategy search — 2026-11-25 (BACKTESTS + live public-data measurements only)

Asked by Owner (t49u, t50u, t52u-t55u): find a strategy that works, scrap losers, test 1-trade-a-day to 1-trade-a-minute, Ichimoku and
other TA, arbitrage, multi-pair, memecoins/pumps, "everything you can think of", wallets <= $1,000. Paper/backtest only.
No API keys, no orders, no money moved. Omarchy services NOT touched. Box copies of the live bots NOT started.

Code + raw results: the research workdir (lib/eng.py engine, lib/strats.py families, sweep.py, cands.py, gridsweep.py, fx_mm.py,
pumps.py, wick_univ.py, wick_mix.py, ml_wf.py, fng.py, listings.py, arb/*). Result files in the research workdir

## Data (public Coinbase Exchange candles, downloaded 2026-11-25 ~01:30 PST)
11 majors (BTC ETH SOL XRP DOGE ADA LINK AVAX SUI XLM LTC): 1d & 1h 2023-11-21..2026-11-25 (4h = resampled 1h), 15m 365d, 5m 120d,
1m 45d (BTC ETH SOL XRP DOGE LINK). 16 memecoins + 22 low-volume "small caps" (avg daily Coinbase $vol $0.3-5M): 1h 2y, 5m 180d (part).
Stablepairs EURC-USDC etc 1m 60d. Fear&Greed (alternative.me). 59 new USD listings (daily). Live L2 book + Kraken/Gemini tickers.

## Fees / costs used (all results AFTER these)
- Coinbase Advanced US Intro: 0.50% maker / 0.90% taker (Coinbase blog 2026-09-16). Round trip 1.0% maker-maker, 1.8% taker-taker.
- Slippage: 0.05% per taker fill on majors; memes/small caps: measured $200 market-buy impact (data/spreads_now.json, min 5bp).
- Fill rules: signal on closed bar, act next bar; maker limits fill only if price trades THROUGH; TP never on entry bar; same-bar TP+SL = SL.
- Scenarios: Kraken Pro Tier 1 0.40/0.80 (kraken.com/pro/fees); "perp2" = 0.10%/side + 0.03% slip (conservative for Coinbase US
  perp-style futures, $0.15/contract minimum); funding not in base perp numbers (sensitivity below).
- Split: train = first 2/3 of each timeframe's window, HELD-OUT = last 1/3 (for 1h/4h/1d: Nov 23 2025 - Nov 25 2026, a bear year:
  BTC -30%, ETH -41%, SOL -47%, XRP -53%, DOGE -62% buy&hold). Params picked on train only. Also yearly folds (fresh $200 each).
- Drawdown in my engine = closed-trade equity; Freqtrade cross-checks give mark-to-market wallet drawdown.

## Scoreboard — Coinbase spot, $200, 3 slots, held-out
102 family x timeframe cells (EMA cross, MACD, Supertrend, UT-Bot buy/sell, Ichimoku x2 modes, Donchian, RSI rev, Bollinger rev, VWAP rev,
Heikin-Ashi, ADX/DI, BB squeeze breakout, TS momentum, BTC-lead/alt-lag, RelDiscount pairs, wick-catcher, time-of-day; 1m 5m 15m 1h 4h 1d),
1,518 param combos. Best-on-train -> held-out positive: 1 of 102 (1h wick). Every system that traded on >=95% of days LOST
(-$57 to -$197 of $200). Zero-fee rerun: still only 25-31 of 141 combos positive per TF (long-only in a bear year).
Fee wall: BTC median 1-minute move 0.027% vs 1.0-1.8% round trip; only 0.02% of BTC 1m bars even have a 1% high-low range.

## Scrapped (and why)
- All 1m/5m/15m TA systems: fees 30-70x the typical bar move; -$50 to -$197 held-out.
- 1h/4h/1d long-only TA (Ichimoku, Supertrend, MACD, EMA, Donchian, ADX, Heikin, squeeze, tsmom, UT-Bot, VWAP, RSI, BB): negative held-out.
- CURRENT MeanRevBBRsi / main-bot replica (1h): -$45.56 / -$19.34 / +$11.51 by year; trades on ~4% of days. FAILS daily rule. SCRAP.
- CURRENT RelDiscount6h replica: +$78.07 / -$5.82 / +$33.91 by year; trades on ~6% of days; entry knife-edge (exp_d12). FAILS daily rule.
- BUG in both current Freqtrade strategies: use_exit_signal=False, so Freqtrade never calls custom_exit -> their 72h/72-bar time stops
  are NOT active in the omarchy paper bots (freqtrade/strategy/interface.py should_exit). Verified in Freqtrade 2026.10 source.
- Grid (1.2-5% steps) and DCA/safety-order bots: best held-out -$10 (grid 5%/20 lots); bags in a downtrend. Scrap.
- ML (HistGradientBoosting, 20 features, purged split): held-out -$94 to -$197. Scrap.
- Fear & Greed contrarian: best-on-train -$82.6 held-out; 5/36 combos positive. Scrap.
- Time-of-day / weekend: 0/18 positive. BTC-lead/alt-lag: ~0 (too few trades). Scrap.
- Pump ride (memes/small caps): every rule lost both halves (e.g. ride5 -$192 test). Post-pump dip-buy: too few trades. Scrap.
- New listings: 59 USD listings in 299 days: median day1-close -> day31 = -26.2%, 25% positive. Buying listings = scrap.
- EURC-USDC stablepair (0% maker): long-only quoting lost on held-out (-$0.8 to -$6) as EUR/USD fell 2.7%. Scrap.

## Pump/dump event study (1h, 2y, 16 memes + 22 small caps)
Memes, 1h >=+10% & volume >=5x: 87 events, median fwd 4h -3.7%, 24h -4.8%, 72h -5.8%, P(up after 24h)=0.28, peak ~2h after trigger.
Memes >=+20%: 18 events, 24h median -14.2%, P(72h < -10%)=0.67. Small caps >=+10%: 47 events, 24h median -2.8%.
=> pumps mostly dump; spot cannot short, so the only use is "don't chase / exit into pumps".

## Arbitrage (live, real books)
- Triangular, 86 loops via BTC/ETH/USDT legs, level2_batch top of book, 1,084 one-second snapshots (Nov 25 09:37-09:55 UTC):
  best gross edge +0.052% (one second), median best-loop -0.0055%, 0 seconds > 0.10%; 3 taker legs cost 2.7%. Never profitable.
  (A ticker-channel version showed fake 2% edges on UNI-BTC: stale quotes on illiquid books; discarded.)
- 1m closes 30d: ETH loop median |dev| 0.014%; apparent XLM/AVAX >1.5% gaps are stale-close artifacts on thin X-BTC books.
- Cross-exchange Coinbase/Kraken/Gemini, 517 timestamps (~30 min): max gap 0.07% (ETH); 0 samples > 0.2%; costs ~1.7% + transfer.

## Survivors (Coinbase spot) — WickCatcher1h
Rule: every hour, on every pair, rest a post-only limit buy D below the last closed 1h close (cancel/re-place hourly); sell limit +5%
above fill; 48h time stop (taker); no price stop. One slot per pair (capital spread across all pairs; realistic for resting bids).
| Variant | Y1 Nov23-24 | Y2 Nov24-25 | Y3 held-out Nov25-26 | trades/day (Y3) | days w/ trade | DD | Freqtrade check |
| A majors 11, D=5%, $200 | +$36.47 | +$35.64 | +$29.28 (+14.6%) | 0.34 | 11% | 5.0% closed | +$49.6/+$39.1/+$33.4, wallet DD 22.7/14.0/8.5% |
| B alts 38 (16 memes+22 small), D=7%, $200 | n/a | +$35.05 | +$32.93 (+16.5%) | 1.26 | 42% | 2.3-3.8% closed | Y2 +$35.80 (DD 10.4%), Y3 +$37.48 (DD 3.9%) |
| A at $30.77 (main-bot balance) | | | +$4.39 (+14.6%) | | | | +$5.09 (+16.5%) |
Caveats: D=7% for alts was chosen after seeing Y2/Y3 (D=5% lost -$60 in Y2 on alts) -> not a clean out-of-sample pick; Y1 for majors
includes no special event but Y2 includes the Oct-2025 crash. Neighbourhood (majors, 3-slot sweep): D 5-7% x TP 3-5% x hold 48-96h mostly
positive; TP 1.5% and hold 12h negative. Fails Owner's strict "a trade every day" rule (11-46% of days have a fill), but it places
orders every hour on every pair.
Wallet size: fees are % so return % is ~flat from $100 to $1,000 (A: +14.6% held-out at every size with 11 slots). Coinbase min order
$1 (quote_min_size 1 USD; Freqtrade min stake $1.05): $30.77 works for 11 pairs ($2.80/bid) but NOT for 38 alts ($0.81/bid) — B needs >= ~$45.
Fee drag ~49-58% of gross profit at every size.

## If Owner opens a Coinbase US perp-style futures account (NOT tested live; needs his decision; leverage + contract sizes)
Same engine, long+short via inverted prices, 0.10%/side + 0.03% slip, $200 3 slots, yearly folds Y1/Y2/Y3 and with 20%/yr funding cost:
- 4h BB-squeeze breakout L/S: +$140.9 / +$202.9 / +$46.4 (20% funding: +$112 / +$172 / +$26); 0.59 trades/day, 31% days.
- 1d Ichimoku TK+cloud L/S: +$170.9 / +$55.0 / +$60.7 (20% funding: +$134 / +$31 / +$32); 0.09 trades/day.
- 1d MACD L/S: +$770 / -$141 / +$188. 1h RelDisc L/S: -$67 / -$72 / +$75 (64% days). Not robust.
Daily TA trend systems become profitable once shorting + low fees exist (time-series momentum, Moskowitz-Ooi-Pedersen 2012).
Constraint: nano BTC perp = 0.01 BTC (~$590 notional) -> a $200 wallet needs ~3x leverage for one contract.

## Sources
Coinbase fee cut: https://www.coinbase.com/blog/were-lowering-fees-for-many-active-traders-on-coinbase-advanced ;
Coinbase stablepair fees: https://help.coinbase.com/en/exchange/trading-and-funding/exchange-fees ;
Kraken Pro: https://www.kraken.com/pro/fees , https://support.kraken.com/articles/cross-platform-fee-tier-changes ;
Gemini: https://www.gemini.com/fees/activetrader-fee-schedule ; Coinbase US perps: https://www.coinbase.com/blog/perpetual-futures-have-arrived-in-the-us ,
https://assets.ctfassets.net/k3n74unfin40/4NUcmzSIiQpa6kyg5t0eE6/e46de319573b782f3dbee6794b7fbad1/Fee_Schedule_as_of_08172026.pdf ;
Budish-Cramton-Shim QJE 2015 https://academic.oup.com/qje/article/130/4/1547/1916146 ; Aquilina-Budish-O'Neill QJE 2022 https://academic.oup.com/qje/article/137/1/493/6368348 ;
Makarov-Schoar JFE 2020 https://doi.org/10.1016/j.jfineco.2019.07.001 ; BIS WP 1087 Crypto carry https://www.bis.org/publications/working-paper-1087-crypto-carry.pdf ;
Moskowitz-Ooi-Pedersen JFE 2012 https://doi.org/10.1016/j.jfineco.2011.11.003 ; Avellaneda-Stoikov 2008 https://doi.org/10.1080/14697680701381228 ;
Gatev-Goetzmann-Rouwenhorst RFS 2006 https://doi.org/10.1093/rfs/hhj020.

## Ready-to-deploy (NOT deployed): ./deploy_2026-11-25 (see README.md there)

## 2026-11-25 02:17–02:26 PST — deployed to omarchy (paper only)
- Stopped+disabled paper-main (0 trades, realized $0.00, $30.77), freqtrade-meanrev (0 trades), freqtrade-reldisc (0 trades). Files/DBs kept.
- Enabled freqtrade-wick_majors / wick_alts / wick_main30 (dry_run, no keys, safety_check ok) and paper-perp-squeeze (custom paper script, deploy_2026-11-25/perp_squeeze/), using public US perp-style futures `*-20DEC30-CDE` candles + public hourly funding_rate; 0.10% fee + 0.03% slip per side.
- healthcheck.sh now watches the 4 new services; README.md updated; `~/paper-trading/paperstatus.sh` = one-call status.

## 2026-11-25 09:18 PST — daily check (routine)
- omarchy: all 4 services + healthcheck.timer active, NRestarts=0. No suspend entries in journal since deploy.
- ~7h since deploy: wick_majors 11 open resting bids / 0 fills; wick_alts 38 / 0 fills; wick_main30 11 / 0 fills; perp-squeeze 0 trades, equity $200.00. Realized P&L 0.0% on all.
- Too early for the full-day rule (deadline ~02:17 PST Nov 26). No swap. Two 429s at 02:17-02:18 startup only.

## 2026-11-26 09:15 PST — daily check (routine)
- omarchy: all 4 services + healthcheck.timer active, NRestarts=0, uptime 2d10h, no suspend entries in last 24h.
- ~31h since deploy (paper): wick_alts 2 fills: MOODENG/USD filled 00:40 PST, sold 03:03 PST at +4.99% (+$0.26 on the $200 wallet, ~+0.13%); DEGEN/USD filled 03:15 PST, still open. 37 resting bids.
- wick_majors 0 fills (11 resting bids), wick_main30 0 fills (11 resting bids), perp-squeeze 0 trades (equity $200.00): all three FAIL the one-trade-per-day rule.
- BACKTEST sweep (wick_univ.py, own engine, 0.5%/0.9% fees, Y2 Nov24-Nov25 / Y3 Nov25-Nov26) of tighter discounts to force daily fills on majors:
  D2%/TP3%: -$174.89 / -$136.64 (77%/62% days w/ trade); D3%/TP3%: -$98.20 / -$12.52 (50%/34%); D3%/TP5%: -$100.11 / -$30.16;
  D4%/TP4%: -$42.77 / +$21.92 (28%/17%); D4%/TP5%: -$48.74 / +$36.02 (27%/17%). All universes ('all' 49 pairs, alts 38) lose in Y2 at D<=4%.
  => Tightening the discount to trade daily loses money after fees. No better-tested daily-trading candidate -> no swap today.


## 2026-11-27 01:31–01:50 PST — 47h paper review + new BACKTEST round + one swap
### omarchy paper results since 2026-11-25 02:17 PST (~47h)
- wick_majors ($200): 0 fills (11 resting bids), P&L $0.00 (0.0%), 47h without a fill.
- wick_main30 ($30.77): 0 fills, $0.00 (0.0%), 47h without a fill -> RETIRED (see below).
- wick_alts ($200): 2 fills. MOODENG +4.99% closed (+$0.26 = +0.13%); DEGEN filled 11-26 03:15 PST at 0.000749, open, mark 0.000681 (~-$0.48 unrealized, time-stops ~11-27 03:15 PST). Last fill ~22h ago.
- perp-squeeze ($200): 0 trades, equity $200.00, 47h without a trade.
- Why no fills: public 1h candles 11-25 10:17 UTC -> now: the worst hourly low vs prior close on the 11 majors was -1.36% (BTC) to -2.06% (ADA), best spike +3.37% (SUI);
  WickCatcher bids sit 5% below -> correctly unfilled. Bots are healthy (heartbeats, NRestarts=0); the market has been calm and drifting up (+5% to +12%).
### New BACKTESTS (box, research2026/*.py, copies in deploy_2026-11-27/research). Train = Y1 Nov23-24 + Y2 Nov24-25; held-out = Y3 Nov25-Nov26. $200.
Spot fees 0.5% maker / 0.9% taker + measured impact; perp = 0.10%/side + 0.03% slip + 20%/yr funding COST on every open hour (long and short);
perps use Coinbase spot candles as the price proxy (CDE perps only listed since 2025; no funding-rate history is public -> funding-informed spot entries NOT testable).
1. perp_sweep.py: all 15 TA families x params, L/S, 15m/1h/4h, 11 majors (1320 runs). 121/892 1h-4h runs positive in both train years; 78 of those positive held-out.
   No run with >=60% held-out days-with-trade was positive in train AND test (the two candidates: 1h wick d2% -$94.31 held-out; 4h MACD -$39.08).
   15m (1y data, train first half/test second half): 66/428 positive in both; all daily-ish (>=60% days) 15m runs lose in test.
   Train-best per family (3 slots), held-out Y3: 1h wick L/S d5/tp5/48-96h +$82.31 (Y1 +190.45, Y2 +290.59; 17% days, DD 20.5%; all 18 d=5% neighbours positive in Y3);
   4h ema 9/200 L/S +$214.34 (14% days); 4h wick d7 +$124.08; 4h Ichimoku TK -> +$6.82; 4h squeeze +$26.07; UT-bot -$122.84; MACD -$79.72; Supertrend -$60.14; Donchian -$92.11.
2. perp_combo.py: books built from train-ranked families sharing one wallet (to raise trade days): best top4/8 slots +$147.56/+$76.19/+$52.13, 61% days but DD 35%;
   other books -$129 to +$31 held-out. Not robust -> rejected.
3. perp_atrwick.py: ATR-scaled wick L/S (bid/offer k x ATR%(24), TP m x ATR%). Train-best 1h k4/m3/48h/floor1%/3 slots: Y1 +$101.56, Y2 +$78.46, held-out Y3 +$76.30 (+38%),
   231 trades, 32% days, DD 24.2%. Daily-ish k=2 variants (70-91% days) lose in 5 of 6 folds. 15m: 3/288 train-positive, 0 positive in test.
4. spot_adapt.py (49 Coinbase USD pairs, spot fees): ATR-scaled and per-pair quantile wick bids. Best train k6 ATR/TP5%/48h/10 slots: +$7.09/+$33.34/held-out +$15.87 (15% days).
   Daily-ish quantile bids (q=0.5%, 71-74% days) lose in train (-$15 to -$31). => spot still can't trade daily profitably at 0.5/0.9%.
5. xsmom.py: daily/4h cross-sectional momentum. Spot top-1 rotation: big numbers but DD 55-94% and maker-at-close fills assumed (taker versions mostly negative held-out) -> rejected.
   Perp long-top/short-bottom 11 majors: 15/42 train-positive, ALL negative held-out (-$5 to -$108). Rejected.
### Swap (paper only, omarchy 01:42 PST)
- Stopped+disabled freqtrade-wick_main30 (final: 11 resting bids, 0 fills, $0.00). DB/config kept. Reason: failed the 1-trade/day rule and duplicated wick_majors' signals.
- New paper-perp-atrwick (deploy_2026-11-27/perp_atrwick): 1h ATR-wick L/S k4/m3/48h/1% on public CDE perp candles; $200, 3 slots; 0.10%+0.03%; public hourly funding.
  safety_check ok, dry_run true, no keys. healthcheck.sh, paperstatus.sh, README.md updated (backups *.bak_2026-11-27). 4 bots total.
- Kept wick_majors (held-out +$29.28, nothing spot beats it), wick_alts (the only one filling), perp-squeeze (held-out +$26 after funding; 0 trades over 47h is plausible at 31% days).

## 2026-11-27 09:20–09:33 PST — wider universe / second timeframe BACKTESTS + swap of paper-perp-squeeze
Why: paper-perp-squeeze had 0 trades in ~55h (equity $200.00) and failed the one-trade-per-day rule.
Scripts: research2026/perp_wide.py, perp_wide2.py, perp_wide_check.py, perp_wide_check2.py, dl_wide.py (copies + result CSVs in deploy_2026-11-27b/research).
Data: fresh public Coinbase Exchange 1h spot candles (data_wide/, to 2026-11-27 17:00 UTC) for the spot proxies of all 24 listed `*-20DEC30-CDE` perps
(11 majors + ZEC BNB PAXG BCH HYPE AAVE NEAR ONDO DOT ENA HBAR PEPE SHIB; BNB from 2025-10, HYPE from 2026-02, PAXG from 2025-05, ENA from 2025-06, PEPE from 2024-11, rest 3y).
Same engine/cost model as perp_atrwick.py: 0.10%/side + 0.03% slip, funding 20%/yr COST on every open hour; $200. Folds unchanged: TRAIN Y1 Nov23-24 + Y2 Nov24-25, HELD-OUT Y3 Nov25-Nov26.
Sanity: maj11 k4/m3/48h/1%/3 slots on the new data gives held-out +$88.90 (vs +$76.30 before; the data start moved 2 days).
### BACKTEST results (held-out Y3 numbers; params chosen on train folds only)
| BACKTEST candidate | Y1 train | Y2 train | Held-out Y3 net | Y3 % | trades | % days w/ trade | max DD |
|---|---|---|---|---|---|---|---|
| current paper-perp-atrwick: 11 majors 1h k4/m3/48h/fl1%, 3 slots | +$84.77 | +$76.05 | +$88.90 | +44% | 232 | 32% | 22.9% |
| **24 roots, 1h ATR-wick k4/m3/24h/fl0.5%, 3 slots (train-best 1h-only wide) -> DEPLOYED** | +$182.06 | +$181.27 | **+$46.99** | +23% | 417 | **55%** | 23.3% |
| 24 roots, 1h k4/m3/48h/fl1% (= current params, wider universe), 3 slots | +$96.54 | +$170.93 | +$62.44 | +31% | 372 | 51% | 30.8% |
| 24 roots 1h k3/m2/24h/1% + 4h wick k3/m2/12 bars, shared wallet, 3 slots (naive timing) | +$258.55 | +$314.03 | +$81.93 | +41% | 764 | 78% | 24.3% |
|  same, LIVE timing (4h fills only known at 4h close, stamps +3h) | +$47.43 | +$262.73 | +$2.82 | +1% | 820 | 78% | 36.3% |
| 24 roots 1h k3.5/m3/24h/0.5% + 4h wick k3/m2/24, shared, 3 slots (train-best with live timing, train days>=50%) | +$146.73 | +$245.09 | +$110.65 | +55% | 562 | 65% | 20.1% |
- 1h+4h shared-wallet books: with honest live timing only 99/165 configs with train-min>=$20 and train days>=50% are positive held-out (median +$16.95); direct neighbours of the
  +$110.65 pick are -$2.72 and -$6.09 -> slot-allocation path-dependence, NOT deployed. Split sleeves ($100+$100) are worse (median ~-$1). 1h+4h EMA 9/200: high train, held-out mostly <=+$100 at <=46% days with 3 slots.
- 1h-only wide: all 16 k4/m3 variants (mh 24/48, floor 0.5/1%, 3/5/8/10 slots) are positive in all three folds (held-out +$18 to +$68, 51-56% days). Lower k (3-3.5, 64-80% days) loses held-out with 3 slots.
- Stress on the deployed config (held-out Y3): slip 0.10% +$37.56; funding 40%/yr +$36.35; fee 0.15%+slip 0.10% +$6.63; ex HYPE/BNB/PAXG +$22.52 (45% days);
  ex ZEC +$8.78; top-12 perp-volume roots only +$64.22 (36% days); the 13 new roots alone -$15.41. Monthly Y3: 6 of 13 months negative; longest gap 6d09h; last 60 days 52% days with a trade.
  => The edge is thin and leans on a few roots (ZEC, BNB, PEPE, ADA); paper test only.
### Swap (paper only, omarchy 09:29 PST)
- Stopped + disabled `paper-perp-squeeze` (final status saved to ~/paper-trading/perp_squeeze/final_status_2026-11-27.json: 0 trades, $200.00). Files kept.
- New `paper-perp-atrwick-wide` (~/paper-trading/perp_atrwick_wide, deploy bundle deploy_2026-11-27b/perp_atrwick_wide): perp_atrwick_paper.py logic on all 24 CDE perp roots,
  k=4, m=3, max_hold 24 bars, floor 0.5%, $200, 3 slots, 0.10%+0.03%, public hourly funding; new: fills with no free slot are kept as unfunded "shadow" trades (backtest-faithful).
  safety_check ok (dry_run true, no keys); all 24 roots return public candles; heartbeats every ~60s, NRestarts=0. healthcheck.sh / paperstatus.sh / README.md updated
  (backups *.bak_2026-11-27b). Bots now: wick_majors, wick_alts, perp-atrwick, perp-atrwick-wide (4).

## 2026-11-28 ~09:20 PST — BACKTEST round: hunting for a >=70%-days perp candidate (box only, nothing deployed)
Why: wick_majors 0 fills/24h, paper-perp-atrwick 0 new trades/24h, paper-perp-atrwick-wide 0 trades since Nov 27 09:29 PST.
Script: the research workdir -> results/perp_nov28.csv (504 rows). Same data (data_wide, 24 CDE perp roots, spot proxies), engine (perp_wide.wick / eng.portfolio / eng.run_pair),
cost model (0.10%/side + 0.03% slip + 20%/yr funding cost) and folds (TRAIN Y1 Nov23-24 + Y2 Nov24-25, HELD-OUT Y3 Nov25-Nov26). $200.
Sanity: 24 roots k4/m3/24h/fl0.5%/3 slots reproduces the deployed number exactly (+$182.06 / +$181.27 / +$46.99, 55% days).
Tested: A) 1h ATR-wick L/S, k 3/3.5/4 x m 2/3 x mh 12/24/48 x floor 0.5/1% x slots 3/5/10/16/24, keyed per root+side or ONE position per root (360 rows);
B) 1h RSI(2) fade L/S (thr 5/10, with/without close outside BB(20,2)), exit RSI2 crosses 50 or 6/12h stop, taker or post-only entry, slots 3/10/24;
C) 1h Bollinger(20, 2.0/2.5) fade L/S, exit at mid or 6/12h stop. (Pooling majors+wide = the 24-root book with per-root caps = A.)
### BACKTEST results
| BACKTEST config | Y1 | Y2 | Held-out Y3 | Y3 trades | Y3 % days | Y3 max DD |
|---|---|---|---|---|---|---|
| deployed wide k4/m3/24h/0.5%, 3 slots (reference) | +$182.06 | +$181.27 | +$46.99 | 417 | 55% | 23.3% |
| same, 10 slots | +$76.10 | +$51.90 | +$18.20 | 677 | 56% | 16.0% |
| same, 24 slots | +$38.83 | +$38.68 | +$7.43 | 851 | 56% | 8.7% |
| same, 24 slots, one per root | +$39.94 | +$34.97 | +$6.52 | 844 | 56% | 9.4% |
| k3.5/m3/24h/0.5%, 10 slots (best all-3-positive with high days) | +$55.17 | +$19.91 | +$33.59 | 1001 | 66% | 18.6% |
| k3.5/m2/24h/0.5%, 10 slots | +$29.80 | +$0.90 | +$26.26 | 1038 | 67% | 18.8% |
| k3/m3/24h/0.5%, 24 slots | +$11.21 | -$18.03 | +$7.91 | 2069 | 83% | 22.6% |
| k3/m2/12h/0.5%, 24 slots | +$4.08 | -$42.24 | -$23.71 | 2169 | 84% | 17.8% |
| best RSI(2) fade (thr5, BB filter, 12h, post-only, 24 slots) | -$57.62 | -$48.58 | -$105.14 | 6225 | 100% | 53.8% |
| best BB fade (k2.5, 6h stop, post-only, 24 slots) | -$72.22 | -$87.83 | -$68.66 | 4671 | 100% | 38.6% |
- More slots do NOT raise days-with-trade (fills are the bottleneck, 55-56% at k4 for 3..24 slots); they only shrink stakes and profit. One-per-root cap changes little.
- 0 of 504 rows are positive in Y1, Y2 and Y3 with >=70% held-out days (0 even with >=70% Y2 days and positive train). Max held-out days among all-3-positive rows: 67% (k3.5).
- k3.5/m3/24h/0.5%/10 slots trades more days than the deployed wide bot (66% vs 55%) but makes LESS held-out (+$33.59 vs +$46.99); neighbours fragile
  (floor 1% -> Y2 -$0.45; 16 slots -> Y2 -$0.59; 12h stop -> Y2 -$20.88).
- All 1h RSI(2)/Bollinger fades trade ~100% of days and lose in every fold after costs: scrap.
=> No candidate meets >=70% days + positive Y1/Y2/Y3. Nothing deployed; no config/paper script made.

## 2026-11-28 evening (21:50–23:50 PST) — BD-4 "patterns that precede big moves" research (Owner t59u: >=55% win rate, spot)
All BACKTESTS (no orders, no keys). Code/results: the research workdir (venv ../pyenv). Fees in every number: maker 0.5% / taker 0.9%,
taker slip per pair (live L2 snapshot spreads.json, min 5bp, default 0.2%). Fill rules as engine: post-only bid fills only if low trades THROUGH,
TP never on fill bar, same-bar TP+SL = SL. Y1 = ..2024-11-24, Y2 = 2024-11-25..2025-11-24 (selection), Y3 = 2025-11-25..2026-11-28 (held-out).
### Data
- ds.parquet: 102 currently-listed Coinbase USD pairs (1h, 2023-11..2026-11-29) + Binance public 1h klines (taker-buy vol, trade count) for 68 overlaps.
- ds2.parquet (survivorship-reduced): 447 pairs = every Coinbase USD product incl. 62 DELISTED whose 30d $vol ever hit $100k; causal liquidity
  filter at signal time (trailing-7d avg >= $250k/day). 5 delisted pairs had no candles (NU, REP, VGX, RGT, OMG). MOG excluded (tick = 5.9% spread).
### Event study (evstudy.py, train vs held-out lift; res/evstudy.txt)
- Base P(high within 24h >= +8%) 15.2% train / 12.4% held; >= +15%: 4.4% / 3.5%; >= +30%: 0.8% / 0.7%.
- Best predictors of a big up-move are VOLATILITY, not direction: top-decile ATR% lift 2.7x (+8%/24h) to 5.4x (+30%/24h), same held-out;
  24h range, BB width, 7d distance from low, prior 1-7d returns, 24h volume vs 30d. Volatility COMPRESSION (BB squeeze) does NOT precede moves
  (onset median bbw percentile 0.60-0.69). Onsets of +15% moves start right after a DOWN bar (r1 median at the 12th pct, up_run=0).
- Breakout/momentum chasing ("catch the pump early", taker entry, TP/SL 3-12%) loses after fees in every variant: held-out win 33-37%, ~-2%/trade.
### Model rule that works = buy a deep dip while the tape is already hot (not a +30% pump predictor)
- LightGBM 'setup quality' classifier (57 closed-bar features) on post-only dip bids (bid close*(1-d), 3 bars), label = net win of
  +TP maker / 48h time stop, NO price stop. Selected setups (Y3, d4/tp5) are market-wide capitulations: coin -13% 24h, -26% 7d, RSI ~27,
  BTC -9% 24h, market median -11% 24h, only ~4% of coins up over 4h, high ATR. Gain importance: atrp .138, btc24 .098, m_pump .066, m_r24 .053,
  dow .046, m_vspk .044, btc4 .039, m_r4 .039, r168 .032, hour .031. Binance taker-flow features add little.
- Checks (diag.py on ds, d4/tp5/48h): permuted labels -> collapses to base (56-60% win, -$90..-$187); features lagged 1 extra bar -> weaker
  but still + at q>=.93 (no lookahead sign); B2/variant c (trailing 30d quantile threshold) LOSES (-$13..-$192): lets thousands of low-score
  fills through; edge only lives in the top few % of scores, so an ABSOLUTE frozen threshold is required. Variant b (refit Y1+Y2, same abs thr) +, few trades.
- Neighbour grid (ds, 24 cells dip 2-5% x tp 3/5/8 x hold 24/48): Y3 3-slot positive in 6/24 at q.90, 12/24 q.93, 16/24 q.95, 19/24 q.97, 22/24 q.98, 23/24 q.99.
### Audit, FIXED stake $66.67 x 3 slots (audit.py, ds2 447 pairs incl. delisted, frozen Y1 model + Y2-quantile abs threshold)
| rule | Y2 n / win / net / DD | Y3 n / win / net / DD / %days | Y3 ex-top3 | Y3 2x taker slip | Y3 worst month |
|---|---|---|---|---|---|
| d4 tp5 48h q.95 (thr 0.931866) CHOSEN | 376 / 89.4% / +$539.05 / 7.7% | 512 / 86.3% / +$331.48 / 34.4% / 58.5% | +$342.23 | +$263.22 | -$130.73 |
| d4 tp5 48h q.93 | 621 / 87.8% / +$689.91 / 10.0% | 874 / 86.3% / +$575.77 / 28.8% / 77.5% | +$313.53 | +$459.24 | -$124.49 |
| d4 tp5 48h q.97 | 157 / 92.4% / +$287.85 / 11.8% | 143 / 90.2% / +$171.05 / 19.3% / 17.6% | +$116.70 | +$151.99 | -$17.82 |
| d3 tp5 48h q.97 | 267 / 89.5% / +$438.29 / 3.9% | 218 / 89.4% / +$230.86 / 20.9% / 29.3% | +$185.78 | +$201.79 | -$33.44 |
Liquidity check (fill bar and TP bar $vol >= 20x stake): <=1.4% of trades fail; q.95 liquid-only Y3 +$425.18. Avg win +4.0%, avg loss -17.9%.
### Walk-forward (wf2.py refit every 2 months, causal; eval3.py fixed stake; threshold picked per spec on Y2 only)
- res/eval2_*.csv portfolio $ (pf*_net) are INVALID — compounding blow-up in eng.portfolio with these high-win trades (20-80x naive). Use eval3_fixed.
- With Y2-picked threshold, Y3 fixed-stake net is positive for every dip spec except d3/tp3 (-$20.97); e.g. d4 tp5 48h thr .90: Y2 622 / 89.5% /
  +$876.12 -> Y3 247 / 89.5% / +$222.48 / DD 23.8% / 29% days. Cliff: thr .80 loses in Y2 and Y3. d7 rows look larger but were NOT liquidity-audited.
### Decision + deploy
- Chosen (predeclared from Stage A Y2 table: dip 4% / TP 5% / 48h at the 95th pct had the highest Y2 mean (+2.77%/trade, n=794) of any row with n>=750): frozen B1 model
  res/b1_ds2_d4_tp5_sl0_h48.txt + threshold 0.931866. Passes: held-out win 86.3% >= 55%, +$331.48 after fees, causal, neighbours/ex-top3/2x slip positive.
  Risks: no price stop (losers avg -18%, worst single -62% in ds), DD 34%, model frozen since Nov 2024, backtest fill model, cross-sectional universe.
- Package: ./deploy_2026-11-28_premove (standalone paper script; Freqtrade can't do the 400-pair cross-sectional features
  faithfully). Parity vs research scores: corr 0.9999 / 0.9965 on two timestamps. Deployed 2026-11-28 23:40 PST on omarchy as
  paper-premove.service (~/paper-trading/premove, own venv + IPv4-first .pth, safety_check, dry_run, no keys). Total paper bots now 5.
- 23:51 PST the healthcheck restarted it (no state.json during the ~14 min first backfill). Fixed: state.json written at start + touched every
  25 pairs while fetching; restarted 23:59. First heartbeat 2026-11-29 00:13 PST: 385 pairs loaded, 100 liquid pairs scored, 1 signal (HONEY-USD 0.9342 -> paper bid).

## 2026-11-29 09:18 PST — daily check (routine)
- omarchy online, up 5d10h, no suspend/lid entries in last 36h. All 5 paper services + healthcheck.timer active, NRestarts=0 on current processes. Heartbeats ~09:05–09:19 PST.
- paper-premove was restarted by healthcheck at 23:51 PST Nov 28 (state.json missing during first backfill; already noted and fixed at 23:59). Running since then; first heartbeat 00:13 PST. No further restarts.
- No strategy swap. All five had at least one fill in the last 24h (premove: since 00:13 start), so none fail the one-trade-per-day rule today. No unused better-tested candidate waiting.

### Paper results (logs / DBs only; not backtests)
- **wick_majors** ($200): 1 closed fill lifetime. ETH/USD bought 2026-11-27 07:05 PST at 1636.13 (stake $18.09), 48h time-stop exit 2026-11-29 06:51 PST at 1656.67, close_profit +0.2479% / +$0.0451 (target +5% not reached; min 1603.01 max 1682.55). Wallet realized +0.023%. 11 resting bids, 0 open fills.
- **wick_alts** ($200): New: USELESS/USD 48h time-stop exit 2026-11-29 06:51 PST at 0.07095, entry 2026-11-27 07:06 PST 0.07148, −1.729% / −$0.09105 (min 0.06591 max 0.0743). TRUMP/USD still open: buy fill 2026-11-27 21:07 PST at 0.8046, stake $5.24, amount 6.516, min 0.7172 max 0.8052; 48h exit due ~2026-11-29 21:07 PST. No fresh mark at check time. Closed lifetime: MOODENG +4.992% / +$0.2627 (roi), DEGEN −13.817% / −$0.7285 (time_48h), USELESS −1.729% / −$0.09105; net −$0.5568 (−0.278% on $200). Closed 1/3 wins. 37 resting bids + 1 open fill. One Coinbase 429 fetching TRUMP 1h candles at 02:00 PST; bot still running.
- **paper-perp-atrwick** ($200, 11 roots): All 3 positions (entered 2026-11-27 07:01 PST) exited on time48h at 2026-11-29 07:01 PST. BTC long +0.105% / +$0.0699 (entry 59664.92 → 59847.04, funding $0.0197). ETH long −0.87% / −$0.5801 (1666.70 → 1655.50, funding $0.0047). SOL long +1.127% / +$0.7514 (70.91 → 71.85, funding $0.0213). realized +$0.2412, fees $0.4006, funding $0.0457, equity $200.1955 (+0.098%). Flat, 0 open. Closed 2/3 wins.
- **paper-perp-atrwick-wide** ($200, 24 roots): First paper trades (0 as of Nov 28 09:20 check). Closed 3/3 at TP: ONDO short entered 2026-11-28 16:02 PST @ 0.28899, TP 21:01 PST, +1.973% / +$1.3154; ENA long entered 2026-11-29 01:02 PST @ 0.09697, TP 06:01 PST, +2.269% / +$1.5223; BTC short entered 04:01 PST @ 59859.01, TP 05:01 PST, +1.562% / +$1.0482. Open: DOGE short from 06:01 PST @ 0.05743, SHIB short from 07:01 PST @ 0.003596. realized +$3.8859, fees $0.4060, funding $0.0154, equity $202.7582 at 09:19 PST (+1.379%).
- **paper-premove** ($200, 3 x $66.67): First session after 00:13 PST heartbeat. Closed 2/2 TP wins (100% vs 55% bar; n=2 only). HONEY-USD fill 2026-11-28 23:00 PST @ 0.000128544 score 0.9342, TP 2026-11-29 01:00 PST @ 0.0001349712, +3.955% / +$2.6368. HONEY-USD fill 04:00 PST @ 0.000122496 score 0.9487, TP 05:00 PST @ 0.0001286208, +3.955% / +$2.6368. Open: O-USD fill 04:00 PST @ 0.7544928 score 0.9357 TP 0.79221744 (4 bars at last 08:00 PST bar); HONEY-USD fill 08:00 PST @ 0.000119808 score 0.9337 TP 0.0001257984. realized +$5.2736, cash $71.94, equity_mark $204.09 at 09:05 PST (+2.045%). No price stop (losers can be large); no closed losers yet. A BLUR-USD signal at 03:00 PST did not fill within 3h.

## 2026-11-30 09:18 PST — daily check (routine)
- omarchy online, no suspend/lid entries in last 36h. All 5 paper services + healthcheck.timer active, NRestarts=0 on current processes. Heartbeats ~09:05–09:18 PST. Healthcheck last ran 09:18:56 PST, success. paper-premove still on the 23:59 PST Nov 28 process (no further restarts).
- Zero-trade-day rule (since 2026-11-29 09:18 PST): wick_majors FAIL (0 fills, 0 closes); paper-perp-atrwick FAIL (flat, last exits 07:01 PST Nov 29, already counted yesterday); wick_alts PASS (TRUMP time-stop); paper-perp-atrwick-wide PASS (3 TP closes); paper-premove PASS (1 TP close + 1 new fill).
- No strategy swap. No unused better-tested candidate: Nov 26 tighter spot wick discounts lost after fees; Nov 28 perp search had 0 configs with Y1/Y2/Y3 all positive and >=70% held-out days (best more-frequent all-positive was k3.5/m3/24h/0.5%/10 slots, 66% days, held-out +$33.59 vs deployed wide +$46.99, fragile neighbours). Did not add a price stop to premove (audited specs are all sl0; current open losers are inside the already-logged BACKTEST loss/DD envelope).

### Paper results (logs / DBs / premove cache only; not backtests)
- **wick_majors** ($200): no new fills or closes in the last 24h. Lifetime still 1 closed fill: ETH/USD time-stop 2026-11-29 06:51 PST, +0.2479% / +$0.0451. Wallet realized +0.023%. 11 resting bids, 0 open fills.
- **wick_alts** ($200): TRUMP/USD 48h time-stop exit 2026-11-29 20:44 PST at 0.706, entry 2026-11-27 20:43 PST 0.8046, −13.128% / −$0.6917 (min 0.6882 max 0.8052). No new fills. Closed lifetime 4: MOODENG +4.992% / +$0.2627, DEGEN −13.817% / −$0.7285, USELESS −1.729% / −$0.09105, TRUMP −13.128% / −$0.6917; net −$1.2485 (−0.624% on $200). Closed 1/4 wins. 38 resting bids, 0 open fills.
- **paper-perp-atrwick** ($200, 11 roots): no new trades in the last 24h. Still flat after the Nov 29 07:01 PST time-stops. realized +$0.2412, fees $0.4006, funding $0.0457, equity $200.1955 (+0.098%). 0 open.
- **paper-perp-atrwick-wide** ($200, 24 roots): all previously open positions closed at TP, plus one new round-trip, then flat. DOGE short TP 2026-11-29 15:01 PST, entry 06:01 PST @ 0.05743 → 0.05649, +1.466% / +$0.9911. SHIB short TP 15:01 PST, entry 07:01 PST @ 0.003596 → 0.003533, +1.586% / +$1.0804. PAXG short entered 16:01 PST @ 3679.52, TP 18:01 PST @ 3660.55, +0.317% / +$0.2178. Lifetime 6/6 TP. realized +$6.1753, fees $0.8175, funding $0.0097, equity $206.1656 (+3.083%) at 09:18 PST. 0 open, 0 shadows. No new trades after 18:01 PST Nov 29.
- **paper-premove** ($200, 3 x $66.67): third HONEY-USD TP 2026-11-29 20:00 PST (fill 08:00 PST @ 0.000119808 score 0.9337, exit 0.0001257984), +3.955% / +$2.6368. Closed 3/3 TP wins (100% vs 55% bar; n=3 only; all HONEY). New fill: BLUR-USD 2026-11-29 16:00 PST @ 0.0047616 score 0.9343, TP 0.00499968. Open at last closed bar 2026-11-30 08:00 PST (heartbeat 09:05 PST), from cache.pkl last closes: O-USD still open from 2026-11-29 04:00 PST @ 0.7544928, mark 0.56297 (−25.384% / −$16.92 on $66.67, 28 of 48 bars; path min close 0.51251 −32.07%, min low 0.50087 −33.62%; 48h exit ~2026-12-01 04:00 PST); BLUR-USD mark 0.003891 (−18.284% / −$12.19, 16 of 48 bars; path min close 0.00376 −21.03%, min low 0.003564 −25.15%; 48h exit ~2026-12-01 16:00 PST). Combined open mark −$29.11. realized +$7.9105, cash $74.58, equity_mark $178.80 (−10.601% from $200). No price stop. These open losses sit inside the BACKTEST envelope already logged (avg loss −17.9%, worst single −62% in ds, Y3 max DD 34.4%). Left running unchanged.

## 2026-11-30 ~17:55–18:05 PST — GROWTH objective: compounding / sizing study + redeploy (Owner t61u: no trade-per-day bar; grow the paper account as fast as possible). PAPER ONLY
All numbers below are BACKTESTS (no live results) unless marked paper. $200 start, fees included (premove: 0.5% maker / 0.9% taker + spread slip; perp: 0.10%/side + 0.03% slip + 20%/yr funding).
Scripts: research2026/pre/export_trades.py (B1 trade lists = audit.py logic, frozen Y1 model + Y2-quantile abs threshold, + fill-bar $vol), pre/compound.py (event sim,
stake set at entry, hourly MTM equity, liquidity cap stake <= fill-bar $vol/20, spot no leverage), pre/compound_stress.py, research2026/perp_lev.py. Results: pre/res/compound_premove.csv,
compound_stress.csv/.log, results/perp_lev_nov30.csv. Copies + deployed files: freqtrade/deploy_2026-11-30_growth/.
- Reproduction: compound.py fixed-stake ordering reproduces audit exactly (q.95: Y2 376 / +$539.05, Y3 512 / +$331.48). Note: 87% (Y2) / 52% (Y3) of entries share a timestamp,
  so slot allocation is path-dependent: with random tie-breaks the same q.95 fixed-stake Y3 net ranges $302–$455 (median $370). Reported "rnd p10/med/p90" below = 30 random tie-break orders.
- eval2 $ figures stay INVALID (not used). Bootstrap = 14-day block bootstrap of the backtest's own daily MTM returns, 1-year horizon, 4,000 paths (P(loss), P(DD>=50%), P(-80% = ruin)).
### Premove compounding (selected rows; end equity from $200; MTM DD approx: open positions marked close/close_fillbar)
| rule / sizing | Y2 end | Y2 MTM DD | Y3 held-out end (rnd p10–p90) | Y3 MTM DD | Y3 boot P(loss) / P(DD>=50%) / P(ruin) |
|---|---|---|---|---|---|
| q.95 fixed $66.67 x3 (current paper-premove) | $736.54 | 17.0% | $522.89 ($540–$614) | 37.0% | 5.7% / 4.5% / 0% |
| q.95 compound 1/3 equity x3 | $2,480.08 | 29.7% | $706.81 ($787–$1,202) | 61.1% | 13.0% / 54.7% / 1.4% |
| q.95 compound all-in x1 | $6,130.70 | 59.8% | $1,152.97 ($1,684–$4,053) | 77.8% | 17.0% / 95.4% / 12.3% |
| q.93 compound 1/3 x3 | $4,756.39 | 46.3% | $2,112.69 ($1,831–$2,910) | 68.5% | 1.2% / 30.1% / 0.2% |
| q.93 compound 1/2 x2 | $8,386.10 | 50.3% | $2,222.74 ($2,017–$3,678) | 78.7% | 5.2% / 70.8% / 1.4% |
| q.93 compound 20% x5 | $2,192.92 | 32.8% | $995.58 ($1,021–$1,366) | 46.8% | 1.6% / 8.5% / 0% |
| **q.93 compound 15% x8 -> CHOSEN** | **$1,626.53** | **23.2%** | **$865.96 ($799–$952)** | **35.5%** | **0.4% / 0.6% / 0%** |
| q.93 compound 12.5% x8 | $1,315.48 | 21.8% | $734.29 ($665–$755) | 30.5% | 0.2% / 0% / 0% |
| d3 q.97 compound 1/3 x3 | $1,638.18 | 23.7% | $549.10 ($503–$671) | 33.2% | 1.7% / 4.0% / 0% |
- Selection rule (Y2 only, declared before looking at Y3 for the pick): highest Y2 end equity with Y2 MTM DD <= 25%. Top two were d3 q.97 1/3x3 ($1,638) and q.93 15%x8 ($1,627);
  took q.93 15%x8 (6x more trades, smoother neighbours). Full compounding with <=3 slots grows fastest in-sample but held-out DD 61–87% (fails "survivable").
- Naive single-bet Kelly from Y3 trades (p 86%, +4.0% / -17.9%) is >1x equity, i.e. not usable: losses cluster (market-wide flushes, many slots lose together) and spot can't lever.
  The empirical sweep is the honest guide: total exposure ~100% spread over 6–10 positions of 12–18% each is the knee (f=0.18 Y3 $989 / DD 42.6%; f=0.12 $699 / DD 29.4%).
- Stress, chosen config (Y2 / Y3 end): base $1,626.53 / $865.96; 2x taker slip $1,241.89 / $618.35; 3x slip $947.05 / $440.66 (Y3 P(loss) 7.9%); ex top-3 pairs $1,434.01 / $574.76;
  liq cap 1% of bar vol $1,626.45 / $757.28; slots 6 $1,543.79 / $818.03; slots 10 $1,630.18 / $866.53. Y3 worst month -20.0%, 3 negative months. Y2+Y3 continuous: $200 -> $5,624.65, MTM DD 32.2%.
  Max single stake in Y3 $129 -> liquidity not binding at this size (it will bind somewhere in the low $10k's of equity on small caps).
### Perp leverage (perp_lev.py; margin = equity/slots, notional = lev x margin, compounding; liquidation if adverse >= 0.9/lev; 'DD' = pessimistic MAE-at-exit)
| book, 3 slots | 1x Y1/Y2/Y3 end | 2x | 3x | 5x |
|---|---|---|---|---|
| maj11 k4/m3/48h/1% (paper-perp-atrwick) | $274/$239/$294, DD 21–23% | **$343/$267/$392, DD 40–45%, 0 liq** | $384/$191/$416, DD 57–67%, 3 liq | $0/$62/$347 (ruin Y1) |
| wide 24 roots k4/m3/24h/0.5% (paper-perp-atrwick-wide) | $335/$335/$245, DD 30–34% | $371/$323/$271, DD 54–69%, 2 liq | $278/$231/$269 | $175/$56/$90 |
- 10x ruins both books in every fold. Only maj11 at 2x improves all three folds without liquidations -> deployed. Wide stays 1x.
### Bot-slot decision (5-bot cap)
- wick_majors (0 fills since Nov 27; lifetime 1 fill +$0.05; best held-out BACKTEST +$29.28 = +15%/yr) -> REPLACED by paper-premove-growth (Y3 BACKTEST +333%).
- paper-perp-atrwick kept (backtest is the best perp book: Y3 +47% at 1x) and moved to 2x. paper-premove kept unchanged as the validation of the 55%-win rule (open O/BLUR untouched).
- wick_alts kept for now (paper -$1.25, only bot without a growth case; candidate for the next swap).
### Deploy (omarchy, 2026-11-30 18:01 PST, paper only)
- Rebooted ~17:48 PST by Owner: all 5 services + healthcheck.timer came back on their own (Linger=yes), premove state intact (O, BLUR open; 4/4 closed wins, realized +$10.55).
  Found before the reboot: paper-perp-atrwick log showed two processes (duplicate heartbeats + 23 state.json.tmp FileNotFoundError, ~10:23–17:45 PST); no trades were affected
  (flat, trades=3 unchanged); after the reboot only one process.
- freqtrade-wick_majors stopped + disabled (final status freqtrade/final_status_wick_majors_2026-11-30.json; exit 130 = normal SIGINT; reset-failed).
- paper-premove-growth enabled: ~/paper-trading/premove_growth (premove venv + IPv4 .pth, safety_check, dry_run, no keys, own $200, cache.pkl copied to skip backfill).
- paper-perp-atrwick restarted with leverage 2.0 / liq_frac 0.9 (was flat). healthcheck.sh / paperstatus.sh / README.md updated; backups *.bak_2026-11-30.

## 2026-11-30 (Pacific Time) — Day-trade flush / BTC-undershoot / funding tests (PAPER only)

Owner asked for day-trading / TA-signal research focused on crypto. New backtests are isolated in
`the research workdir` (does not overwrite BD-5 compounding files under `pre/`).
Nothing was deployed to omarchy. Full write-up: `the research workdir`.
Rules were predeclared in `PREDECLARE.md` before Y3 was inspected. Same Y1/Y2/Y3 folds and fee
schedule as B1. Compounding is a new cash-based engine, not `eng.portfolio`.

**Do not deploy S1, S2, S3, or the S4 crowding overlay.** Keep the existing paper-premove B1 bot
(4% dip, +5% TP, no hard stop, 48h, Y2-frozen 95th-percentile score). Official B1 fixed-stake
audit remains the baseline: Y2 376 trades, 89.4%, +$539.05, 7.7% DD; Y3 512 trades, 86.3%, +$331.48,
34.4% DD. On an audit-ordered B1 book, our compounder grew Y3 $200 → $666 (net +$466) with ~63%
MTM drawdown.

S1 (raw 12h flush fade, +4% TP / −8% SL, no ML filter): fails Y2 badly on both the 1h wide universe
(383 trades, 34.5% wins, −$1,021 fixed — account blown) and 15m/32 pairs (136 trades, 33.1%, −$340).
Y3 also loses. About half of 1h-Y2 trades were stopped out, many on the fill bar. The 48h hold and
the B1 score filter were doing the work; shortening the hold and taking every −4% flush does not
clear Coinbase Intro fees.

S2 (15m BTC-impulse alt undershoot): Y2 36 trades, 11.1% wins, −$119; Y3 15 trades, 20%, −$24.
Falling-knife entries. Do not deploy.

S3 (conditional extreme funding, Binance Vision BTC/ETH/SOL, through 2026-10-31): the predeclared
−0.05%/8h threshold almost never fires on these three majors (7 SOL events in three years; fade arm
has 2 Y2 trades and 0 Y3 trades). A Y2-frozen 5th-percentile threshold (−0.00686%) has more trades
but loses on Y2 and Y3 for fade, continuation, and unconditional fade. Do not open a futures account
for this.

S4 (BTC OI-up + same-sign extreme 24h funding, trailing 90d quintiles): 169 of 3,375 8h bins flagged.
It does not turn S1–S3 into Y2-viable systems. A labeled add-on on B1 slightly helped Y2 and hurt Y3.
Do not add it to the live paper bot.

If the goal is faster growth, keep testing compounding on the existing B1 book (see BD-5) rather than
replacing it with these day-trade rules. Real money still needs Owner's OK.

## 2026-11-30 PST — wick_alts replacement (Owner: "ok. keep testing"). PAPER ONLY

Goal: maximize paper-account growth; find a held-out candidate to replace `freqtrade-wick_alts` (live paper closed net −$1.25). Rules frozen in `the research workdir` before Y3 selection. Same Y1/Y2/Y3 folds, cash compounder in `daytrade/engine.py` (not `eng.portfolio`), MTM DD cap 40%, 14-day block-bootstrap 1y ruin (path min ≤ 0.2) < 1%, and Y3 daily-return corr vs paper-premove-growth ≤ 0.60.

**Wick_alts bar (recomputed, compound f=1/38, 38 slots):** Y2 $200 → $230.88 (MTM DD 9.5%, ruin 0); held-out Y3 $200 → **$233.68** (+16.8%, MTM DD 4.2%, ruin 0). Fixed-stake Y3 +$31.42 is close to the earlier published +$32.93.

**Family C (daily timing).** Spot long-only SMA/TRB on the 11-major basket all failed the Y2 gate (all lost money; most MTM DD > 40%) — 0.9% taker each way is a hard fee wall on daily flips. Perp L/S SMA/TRB on BTC/ETH/SOL: Y2-selected winner is **SMA50 long/short, 1x, equity/3**. BACKTEST (Coinbase spot daily + Binance Vision 8h funding; Nov 2026 funding unpublished=0): Y2 $200 → $274.96 (DD 26.8%, ruin 0); held-out Y3 $200 → **$326.73** (DD 28.7%, ruin 0). Beats wick Y3 by +$93. Y3 corr vs paper-premove-growth = **−0.108**. Classic trend-following payoff (Y3 26% wins, avg win +21%, avg loss −3%); most Y3 profit from the short side in the ~32% BTC decline. Equity was already $268.78 at end-October, so the Nov-funding hole is not what makes it pass.

Family A (new B1 targets) and Family B (Y1+Y2 retrain of d4/tp5/h48) were not run; C already passed as a diversifier, and B would be redundant with paper-premove-growth.

**Deployed on omarchy 2026-11-30 ~18:30–18:32 PST:** `paper-daily-sma50` (BIP/ETP/SLP, public Coinbase perp data + hourly funding, `trading/.venv` IPv4 `.pth`, safety_check, dry_run, no keys). First valid fill waits for 2026-12-02 00:00 UTC. `freqtrade-wick_alts` stopped+disabled, files/DB kept (closed paper PnL −$1.2485; snapshot `final_status_wick_alts_2026-11-30.json`). Other four paper bots untouched and still heartbeating. Backups `*.bak_2026-11-30_sma50`. Details: `daytrade/replace_wick/EXPERIMENTS.md`.
