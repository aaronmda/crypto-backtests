#!/usr/bin/env python3
"""Usage:
  python run_bot.py                 # paper trading loop (default, no keys needed)
  python run_bot.py --once          # one paper cycle
  python run_bot.py status          # status report (add --live for the live state)
  python run_bot.py --live          # REAL orders; needs COINBASE_API_KEY / COINBASE_API_SECRET (trade-only key)
  python run_bot.py flatten [--live]  # cancel exits and market-sell the open position
Kill switch: create the file bot/KILL to stop new entries (open positions keep their exchange-side bracket)."""
import argparse, logging, sys, time
sys.path.insert(0, __import__("os").path.dirname(__file__))
from config import Config
from broker import PaperBroker, LiveBroker
from trader import Trader

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", nargs="?", default="run", choices=["run", "status", "flatten"])
    ap.add_argument("--live", action="store_true"); ap.add_argument("--once", action="store_true")
    ap.add_argument("--cycles", type=int, default=0, help="stop after N cycles (0 = forever)")
    a = ap.parse_args(); cfg = Config()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(cfg.log_dir.mkdir(parents=True, exist_ok=True) or cfg.log_dir / "bot.log")])
    t = Trader(cfg, LiveBroker if a.live else PaperBroker)
    if a.cmd == "status": print(t.status()); return
    if a.cmd == "flatten":
        if t.state.get("phase") == "IN_POSITION": t._flatten("MANUAL"); t.save()
        elif t.state.get("phase") == "PENDING_ENTRY": t.broker.cancel(t.state["pos"]["entry_oid"]); t.state.update(phase="IDLE", pos=None); t.save()
        print(t.status()); return
    logging.info("starting mode=%s", t.mode); n = 0
    while True:
        try: t.step()
        except Exception as e: logging.exception("step failed: %s", e)
        n += 1
        if a.once or (a.cycles and n >= a.cycles): break
        time.sleep(cfg.poll_seconds)
    print(t.status())

if __name__ == "__main__": main()
