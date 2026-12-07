import sys, time, json, numpy as np, pandas as pd, pytest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.path.insert(0, "./backtest")
from config import Config
from broker import PaperBroker
from trader import Trader
from market import floor_to
from strategy import net_at_tp, pair_signal, regime_ok
import indicators, engine as bt

def bars(closes, start=1_700_000_000, step=3600):
    c = np.array(closes, float)
    return pd.DataFrame({"time": pd.to_datetime(start + step*np.arange(len(c)), unit="s", utc=True),
                         "open": c, "high": c*1.002, "low": c*0.998, "close": c, "volume": 1.0})

class FakeMD:
    def __init__(self):
        self.series = {}; self.minute = {}; self.bidask = {}
    def candles(self, pid, *a, **k): return self.series[pid]
    def minute_lows_highs(self, pid, since): return self.minute.get(pid, [])
    def best_bid_ask(self, pid): return self.bidask[pid]
    def product(self, pid): return {"status": "online", "quote_increment": "0.00001", "base_increment": "0.1", "quote_min_size": "1", "base_min_size": "0.1"}

def make(tmp_path, **over):
    cfg = Config(pairs=["DOGE-USD"], state_dir=tmp_path/"state", log_dir=tmp_path/"logs", kill_file=tmp_path/"KILL", **over)
    md = FakeMD()
    md.series["BTC-USD"] = bars(np.linspace(50000, 60000, 600))           # uptrend -> regime on
    dog = list(np.full(295, 0.10) + np.sin(np.arange(295))*0.0005) + [0.0995, 0.099, 0.097, 0.093, 0.085]  # sharp selloff
    md.series["DOGE-USD"] = bars(dog); md.bidask["DOGE-USD"] = (0.0849, 0.0850)
    return cfg, md

def test_indicator_parity_with_backtest():
    s = pd.Series(np.random.default_rng(1).normal(0, 1, 500).cumsum() + 100)
    assert np.allclose(indicators.rsi(s).dropna(), bt.rsi(s).dropna())
    assert np.allclose(indicators.ema(s, 200), bt.ema(s, 200))

def test_floor_and_tp_math():
    assert floor_to(0.0849876, "0.00001") == "0.08498"; assert floor_to(353.27, "0.1") == "353.2"
    cfg = Config(); assert net_at_tp(30, cfg) > 0.25 and abs(net_at_tp(30, cfg) - 0.744) < 0.01
    assert bt.min_tp(30) < cfg.take_profit

def test_signal_and_regime(tmp_path):
    cfg, md = make(tmp_path)
    assert regime_ok(md.series["BTC-USD"]); s = pair_signal("DOGE-USD", md.series["DOGE-USD"], cfg)
    assert s and s.rsi < 25 and abs(s.limit_price - 0.085*0.995) < 1e-9
    md.series["BTC-USD"] = bars(np.linspace(60000, 50000, 600)); assert not regime_ok(md.series["BTC-USD"])

def full_cycle(tmp_path, exit_bars, expect):
    cfg, md = make(tmp_path); t = Trader(cfg, PaperBroker, md)
    t.step(); assert t.state["phase"] == "PENDING_ENTRY"; lim = float(t.state["pos"]["limit"])
    assert t.broker.available("USD") < 0.2                             # funds held by the order
    md.minute["DOGE-USD"] = [(int(time.time()), lim, lim*1.001)]; t.step()
    assert t.state["phase"] == "PENDING_ENTRY"                          # touching the limit is NOT a fill
    md.minute["DOGE-USD"] = [(int(time.time()), lim*0.999, lim*1.001)]; t.step()
    assert t.state["phase"] == "IN_POSITION"
    md.minute["DOGE-USD"] = exit_bars(lim); md.bidask["DOGE-USD"] = (lim, lim*1.0005); t.step()
    assert t.state["phase"] == "IDLE"
    tr = pd.read_csv(t.trades_path); assert len(tr) == 1 and tr.exit_reason[0] == expect
    assert abs(t.broker.available("USD") - (30.77 + tr.pnl_usd[0])) < 1e-3
    return t, tr

def test_take_profit_cycle(tmp_path):
    t, tr = full_cycle(tmp_path, lambda L: [(int(time.time()), L, L*1.036)], "TP")
    assert tr.pnl_usd[0] >= 0.25 and abs(tr.pnl_usd[0] - 0.745) < 0.03

def test_stop_cycle_and_daily_limit(tmp_path):
    t, tr = full_cycle(tmp_path, lambda L: [(int(time.time()), L*0.91, L*1.04)], "SL")   # same bar both -> loss
    assert tr.pnl_usd[0] < -2.5
    t.state["daily"][list(t.state["daily"])[0]] = -3.01
    assert t.entries_blocked() == "daily loss limit reached"

def test_entry_timeout_and_restart(tmp_path):
    cfg, md = make(tmp_path); t = Trader(cfg, PaperBroker, md); t.step()
    t.save(); t2 = Trader(cfg, PaperBroker, md)                         # restart: state restored
    assert t2.state["phase"] == "PENDING_ENTRY"
    t2.state["pos"]["placed"] -= 5*3600; t2.step()
    assert t2.state["phase"] == "IDLE" and abs(t2.broker.available("USD") - 30.77) < 1e-9
    t2.step(); assert t2.state["phase"] == "IDLE"                       # same signal bar is not re-used

def test_kill_switch(tmp_path):
    cfg, md = make(tmp_path); cfg.kill_file.write_text("stop"); t = Trader(cfg, PaperBroker, md); t.step()
    assert t.state["phase"] == "IDLE" and "kill" in t.state["last_block"]

def test_time_stop(tmp_path):
    cfg, md = make(tmp_path); t = Trader(cfg, PaperBroker, md); t.step(); lim = float(t.state["pos"]["limit"])
    md.minute["DOGE-USD"] = [(int(time.time()), lim*0.999, lim)]; t.step()
    md.minute["DOGE-USD"] = []; t.state["pos"]["filled_at"] -= 73*3600; md.bidask["DOGE-USD"] = (lim*1.01, lim*1.011); t.step()
    tr = pd.read_csv(t.trades_path); assert tr.exit_reason[0] == "TIME" and t.state["phase"] == "IDLE"
