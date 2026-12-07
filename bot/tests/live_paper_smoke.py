"""Smoke test against LIVE public Coinbase data with thresholds forced so an entry is placed.
Uses a temp state dir; paper broker only; no keys, no real orders."""
import sys, tempfile, time; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import Config; from broker import PaperBroker; from trader import Trader
import strategy
d = Path(tempfile.mkdtemp())
cfg = Config(pairs=["DOGE-USD", "XLM-USD"], bb_k=-50, rsi_max=101, entry_discount=0.0, state_dir=d/"s", log_dir=d/"l", kill_file=d/"KILL")
strategy.regime_ok = lambda btc: True     # force regime on for the smoke test only
t = Trader(cfg, PaperBroker)
for i in range(4):
    t.step(); print(f"cycle {i}: phase={t.state['phase']} pos={t.state.get('pos')}"); time.sleep(20)
print(t.status()); print(open(t.events_path).read())
