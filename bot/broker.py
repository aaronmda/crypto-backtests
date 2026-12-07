"""Brokers share one interface. PaperBroker simulates fills conservatively against LIVE public prices;
LiveBroker sends real orders through the official coinbase-advanced-py SDK."""
import os, time, uuid
from coinbase.rest import RESTClient
from market import MarketData, _d

class OrderStatus(dict):
    """keys: status in {OPEN, FILLED, CANCELLED, REJECTED}, filled_size, avg_price, fees, exit_kind (TP/SL/MKT)"""

class PaperBroker:
    mode = "paper"
    def __init__(self, md: MarketData, cfg, state: dict):
        self.md, self.cfg = md, cfg
        self.book = state.setdefault("paper", {"balances": {cfg.quote_currency: cfg.paper_start_quote}, "orders": {}})

    def available(self, cur):
        return float(self.book["balances"].get(cur, 0.0))

    def _bal(self, cur, delta):
        self.book["balances"][cur] = self.available(cur) + delta

    def limit_buy_post_only(self, pid, base_size, price):
        bid, ask = self.md.best_bid_ask(pid)
        if float(price) >= ask:
            return None, "post_only would cross"
        cost = float(base_size) * float(price) * (1 + self.cfg.maker_fee)
        if cost > self.available(self.cfg.quote_currency) + 1e-9:
            return None, "insufficient funds"
        oid = "paper-" + uuid.uuid4().hex[:12]
        self._bal(self.cfg.quote_currency, -cost)   # hold funds like the exchange does
        self.book["orders"][oid] = dict(kind="BUY", pid=pid, size=float(base_size), price=float(price), placed=time.time(), status="OPEN", hold=cost)
        return oid, None

    def bracket_sell(self, pid, base_size, tp, stop):
        oid = "paper-" + uuid.uuid4().hex[:12]
        self._bal(pid.split("-")[0], -float(base_size))
        self.book["orders"][oid] = dict(kind="BRACKET", pid=pid, size=float(base_size), tp=float(tp), stop=float(stop), placed=time.time(), status="OPEN")
        return oid, None

    def market_sell(self, pid, base_size):
        bid, _ = self.md.best_bid_ask(pid)
        px = bid * (1 - self.cfg.slippage); size = float(base_size)
        fee = size * px * self.cfg.taker_fee
        self._bal(pid.split("-")[0], -size); self._bal(self.cfg.quote_currency, size * px - fee)
        oid = "paper-" + uuid.uuid4().hex[:12]
        self.book["orders"][oid] = dict(kind="MKT_SELL", pid=pid, size=size, status="FILLED", avg=px, fees=fee, exit_kind="MKT")
        return oid, None

    def cancel(self, oid):
        o = self.book["orders"].get(oid)
        if not o or o["status"] != "OPEN":
            return
        o["status"] = "CANCELLED"
        if o["kind"] == "BUY":
            self._bal(self.cfg.quote_currency, o["hold"])
        elif o["kind"] == "BRACKET":
            self._bal(o["pid"].split("-")[0], o["size"])

    def order(self, oid) -> OrderStatus:
        o = self.book["orders"][oid]
        if o["status"] == "OPEN":
            bars = self.md.minute_lows_highs(o["pid"], o["placed"])
            if o["kind"] == "BUY":
                # conservative: limit buy fills only if price trades THROUGH the limit
                if any(lo < o["price"] for _, lo, _ in bars):
                    fee = o["size"] * o["price"] * self.cfg.maker_fee
                    o.update(status="FILLED", avg=o["price"], fees=fee)
                    self._bal(o["pid"].split("-")[0], o["size"])
                    self._bal(self.cfg.quote_currency, o["hold"] - o["size"] * o["price"] - fee)
            elif o["kind"] == "BRACKET":
                for _, lo, hi in bars:
                    if lo <= o["stop"]:      # stop checked first (same-bar ambiguity -> assume the loss)
                        px = o["stop"] * (1 - self.cfg.slippage); fee = o["size"] * px * self.cfg.taker_fee
                        o.update(status="FILLED", avg=px, fees=fee, exit_kind="SL"); break
                    if hi > o["tp"]:
                        px = o["tp"]; fee = o["size"] * px * self.cfg.maker_fee
                        o.update(status="FILLED", avg=px, fees=fee, exit_kind="TP"); break
                if o["status"] == "FILLED":
                    self._bal(self.cfg.quote_currency, o["size"] * o["avg"] - o["fees"])
        return OrderStatus(status=o["status"], filled_size=o["size"] if o["status"] == "FILLED" else 0.0,
                           avg_price=o.get("avg", 0.0), fees=o.get("fees", 0.0), exit_kind=o.get("exit_kind"))

class LiveBroker:
    """Real orders. Requires a CDP API key with TRADE permission only (no transfer/withdraw)."""
    mode = "live"
    def __init__(self, md: MarketData, cfg, state: dict):
        key, secret = os.environ.get("COINBASE_API_KEY"), os.environ.get("COINBASE_API_SECRET")
        if not key or not secret:
            raise SystemExit("COINBASE_API_KEY / COINBASE_API_SECRET not set; refusing to start live mode.")
        self.c = RESTClient(api_key=key, api_secret=secret.replace("\\n", "\n"), timeout=20)
        self.md, self.cfg = md, cfg

    def available(self, cur):
        cursor = None
        while True:
            r = _d(self.c.get_accounts(limit=250, cursor=cursor) if cursor else self.c.get_accounts(limit=250))
            for a in r.get("accounts", []):
                if a["currency"] == cur:
                    return float(a["available_balance"]["value"])
            if not r.get("has_next"):
                return 0.0
            cursor = r.get("cursor")

    @staticmethod
    def _resp(r):
        r = _d(r)
        if r.get("success"):
            return r["success_response"]["order_id"], None
        return None, str(r.get("error_response") or r.get("failure_reason") or r)

    def limit_buy_post_only(self, pid, base_size, price):
        return self._resp(self.c.limit_order_gtc_buy(client_order_id=str(uuid.uuid4()), product_id=pid,
                                                     base_size=str(base_size), limit_price=str(price), post_only=True))

    def bracket_sell(self, pid, base_size, tp, stop):
        return self._resp(self.c.trigger_bracket_order_gtc_sell(client_order_id=str(uuid.uuid4()), product_id=pid,
                                                                base_size=str(base_size), limit_price=str(tp),
                                                                stop_trigger_price=str(stop)))

    def market_sell(self, pid, base_size):
        return self._resp(self.c.market_order_sell(client_order_id=str(uuid.uuid4()), product_id=pid, base_size=str(base_size)))

    def cancel(self, oid):
        self.c.cancel_orders(order_ids=[oid])

    def order(self, oid) -> OrderStatus:
        o = _d(self.c.get_order(oid))["order"]
        st = o["status"]
        status = {"OPEN": "OPEN", "PENDING": "OPEN", "QUEUED": "OPEN", "FILLED": "FILLED",
                  "CANCELLED": "CANCELLED", "EXPIRED": "CANCELLED", "FAILED": "REJECTED"}.get(st, "OPEN")
        filled = float(o.get("filled_size") or 0); avg = float(o.get("average_filled_price") or 0)
        kind = None
        if status == "FILLED" and o.get("side") == "SELL":
            kind = "TP" if "trigger_bracket" in str(o.get("order_configuration", {})) and avg >= float(
                list(o["order_configuration"].values())[0].get("limit_price", 1e18)) * 0.999 else "SL/MKT"
        return OrderStatus(status=status, filled_size=filled, avg_price=avg, fees=float(o.get("total_fees") or 0), exit_kind=kind)
