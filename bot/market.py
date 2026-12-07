"""Public market data via the official SDK's public endpoints (no auth needed)."""
import time
from decimal import Decimal, ROUND_DOWN
import pandas as pd
from coinbase.rest import RESTClient

def _d(x):
    return x.to_dict() if hasattr(x, "to_dict") else x

class MarketData:
    def __init__(self, client: RESTClient | None = None):
        self.c = client or RESTClient(timeout=20)
        self._products = {}

    def candles(self, pid: str, granularity="ONE_HOUR", bar_seconds=3600, bars=600) -> pd.DataFrame:
        """Return CLOSED bars only, oldest first."""
        now = int(time.time()); end = now; rows = []
        while len(rows) < bars:
            start = end - bar_seconds * 300
            r = _d(self.c.get_public_candles(pid, start=str(start), end=str(end), granularity=granularity))
            cs = r.get("candles", [])
            if not cs:
                break
            rows += cs; end = start
        df = pd.DataFrame(rows)
        for k in ("low", "high", "open", "close", "volume"):
            df[k] = df[k].astype(float)
        df["start"] = df["start"].astype(int)
        df = df.drop_duplicates("start").sort_values("start")
        df = df[df.start + bar_seconds <= now]           # drop the in-progress bar
        df["time"] = pd.to_datetime(df.start, unit="s", utc=True)
        return df[["time", "open", "high", "low", "close", "volume"]].reset_index(drop=True)

    def minute_lows_highs(self, pid: str, since_ts: float):
        """(min low, max high, list of (ts, low, high)) of 1-minute bars that started at/after since_ts (incl. current)."""
        now = int(time.time()); start = max(int(since_ts) - 60, now - 300 * 60)
        r = _d(self.c.get_public_candles(pid, start=str(start), end=str(now), granularity="ONE_MINUTE"))
        bars = sorted(((int(c["start"]), float(c["low"]), float(c["high"])) for c in r.get("candles", [])))
        bars = [b for b in bars if b[0] >= since_ts]   # only bars that STARTED after the order (conservative)
        return bars

    def best_bid_ask(self, pid: str):
        b = _d(self.c.get_public_product_book(pid, limit=1))["pricebook"]
        return float(b["bids"][0]["price"]), float(b["asks"][0]["price"])

    def product(self, pid: str) -> dict:
        if pid not in self._products:
            self._products[pid] = _d(self.c.get_public_product(pid))
        return self._products[pid]

def floor_to(x: float, inc: str) -> str:
    q = Decimal(inc)
    return str((Decimal(str(x)) / q).to_integral_value(rounding=ROUND_DOWN) * q)
