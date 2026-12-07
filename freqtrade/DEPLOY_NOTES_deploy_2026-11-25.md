# Proposed omarchy paper-bot replacement — 2026-11-25 (PAPER / DRY-RUN ONLY, NOT DEPLOYED)

Evidence: ./EXPERIMENTS.md (backtests only). All configs: dry_run true, empty API keys, fee 0.005, Coinbase public data.

| New service | Replaces | Strategy | Wallet | Pairs (slots) | Bid / TP / time stop |
|---|---|---|---|---|---|
| freqtrade-wick_majors | freqtrade-meanrev | WickCatcher1h | $200 | 11 majors (11) | 5% below last 1h close / +5% / 48h |
| freqtrade-wick_alts   | freqtrade-reldisc | WickCatcher1h | $200 | 16 memes + 22 small caps (38) | 7% below / +5% / 48h |
| freqtrade-wick_main30 | paper-main ($30.77 BB+RSI) | WickCatcher1h | $30.77 | 11 majors (11, $2.80/bid) | 5% / +5% / 48h |

Files: WickCatcher1h.py -> ~/paper-trading/freqtrade/user_data/strategies/ ; config_wick_*.json -> ~/paper-trading/freqtrade/ ;
freqtrade-wick_*.service -> ~/.config/systemd/user/ . alts.json + make_configs.py regenerate the configs.

Deploy on omarchy (as the service user):
```bash
systemctl --user disable --now freqtrade-meanrev freqtrade-reldisc paper-main   # keep their DBs/logs as history
cp WickCatcher1h.py ~/paper-trading/freqtrade/user_data/strategies/
cp config_wick_majors.json config_wick_alts.json config_wick_main30.json ~/paper-trading/freqtrade/
cp freqtrade-wick_*.service ~/.config/systemd/user/ && systemctl --user daemon-reload
for c in ~/paper-trading/freqtrade/config_wick_*.json; do python3 ~/paper-trading/safety_check.py $c; done
systemctl --user enable --now freqtrade-wick_majors freqtrade-wick_alts freqtrade-wick_main30
```
Healthcheck: add to ~/paper-trading/healthcheck.sh (and drop the three old check lines):
```bash
check freqtrade-wick_majors.service $H/freqtrade/user_data/logs/wick_majors.log 900
check freqtrade-wick_alts.service   $H/freqtrade/user_data/logs/wick_alts.log 900
check freqtrade-wick_main30.service $H/freqtrade/user_data/logs/wick_main30.log 900
```
Check: `tail ~/paper-trading/freqtrade/user_data/logs/wick_majors.log` should show "Dry run is enabled" and heartbeats;
`freqtrade show-trades --config config_wick_majors.json --db-url sqlite:///$PWD/user_data/tradesv3.wick_majors.dryrun.sqlite`.
Notes: first start downloads 1h candles for 38-49 pairs (public API). Entry bids live 59 min, then are re-placed. Expect many
"entry timeout" log lines — that is the design. Dry-run fee is a flat 0.5%; 48h time-stop exits really cost 0.9% (slightly optimistic).
Freqtrade only runs custom_exit when use_exit_signal=True (set). The OLD MeanRevBBRsi/RelDiscount6h have use_exit_signal=False,
so their time stops never fire — another reason to retire them.
