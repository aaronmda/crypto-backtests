"""State machine: IDLE -> PENDING_ENTRY -> IN_POSITION -> IDLE. One position max. State persisted to JSON."""
import csv, json, logging, os, time
from datetime import datetime, timezone
import pandas as pd
from market import MarketData, floor_to
from strategy import best_signal, net_at_tp

log = logging.getLogger("bot")
TRADE_FIELDS = ["mode", "product_id", "signal_bar", "entry_time", "exit_time", "base_size", "entry_price", "exit_price",
                "entry_fee", "exit_fee", "pnl_usd", "exit_reason"]

def utcnow(): return datetime.now(timezone.utc)
def today(): return utcnow().strftime("%Y-%m-%d")

class Trader:
    def __init__(self, cfg, broker_cls, md: MarketData | None = None):
        self.cfg = cfg; self.md = md or MarketData()
        cfg.state_dir.mkdir(parents=True, exist_ok=True); cfg.log_dir.mkdir(parents=True, exist_ok=True)
        self.mode = broker_cls.mode
        self.state_path = cfg.state_dir / f"state_{self.mode}.json"
        self.trades_path = cfg.log_dir / f"trades_{self.mode}.csv"
        self.events_path = cfg.log_dir / f"events_{self.mode}.jsonl"
        self.state = self._load()
        self.broker = broker_cls(self.md, cfg, self.state)

    # ---------- persistence ----------
    def _load(self):
        if self.state_path.exists():
            return json.loads(self.state_path.read_text())
        return {"phase": "IDLE", "realized_total": 0.0, "daily": {}, "halted": False, "last_signal_bar": None, "n_trades": 0}

    def save(self):
        tmp = self.state_path.with_suffix(".tmp"); tmp.write_text(json.dumps(self.state, indent=1, default=str)); os.replace(tmp, self.state_path)

    def event(self, kind, **kw):
        rec = {"t": utcnow().isoformat(), "mode": self.mode, "event": kind, **kw}
        log.info("%s %s", kind, kw)
        with open(self.events_path, "a") as f: f.write(json.dumps(rec, default=str) + "\n")

    def _log_trade(self, row):
        new = not self.trades_path.exists()
        with open(self.trades_path, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=TRADE_FIELDS)
            if new: w.writeheader()
            w.writerow(row)

    # ---------- risk ----------
    def entries_blocked(self):
        if self.cfg.kill_file.exists(): return "kill switch file present"
        if self.state["halted"]: return "halted: max total loss reached (delete state or set halted=false to resume)"
        if self.state["daily"].get(today(), 0.0) <= -self.cfg.daily_loss_limit_usd: return "daily loss limit reached"
        return None

    def _realize(self, pnl):
        self.state["realized_total"] += pnl
        self.state["daily"][today()] = self.state["daily"].get(today(), 0.0) + pnl
        self.state["n_trades"] += 1
        if self.state["realized_total"] <= -self.cfg.max_total_loss_usd:
            self.state["halted"] = True; self.event("HALT", realized_total=self.state["realized_total"])

    # ---------- main step ----------
    def step(self):
        ph = self.state["phase"]
        if ph == "IDLE": self._idle()
        elif ph == "PENDING_ENTRY": self._pending()
        elif ph == "IN_POSITION": self._in_position()
        self.save()

    def _fetch(self):
        cs = {}
        for pid in self.cfg.pairs:
            try: cs[pid] = self.md.candles(pid, self.cfg.granularity, self.cfg.bar_seconds, bars=300)
            except Exception as e: self.event("DATA_ERROR", pid=pid, err=str(e))
        btc = self.md.candles(self.cfg.regime_product, self.cfg.granularity, self.cfg.bar_seconds, bars=600)
        return cs, btc

    def _idle(self):
        why = self.entries_blocked()
        if why: self.state["last_block"] = why; return
        last_bar = int(time.time()) // self.cfg.bar_seconds
        if self.state.get("last_eval_bar") == last_bar: return     # signals only change once per closed bar
        cs, btc = self._fetch(); self.state["last_eval_bar"] = last_bar
        sig = best_signal(cs, btc, self.cfg)
        from strategy import regime_ok
        from indicators import rsi as _rsi
        rs = {pid: round(float(_rsi(df.close, self.cfg.rsi_len).iloc[-1]), 1) for pid, df in cs.items() if len(df) > 30}
        self.state["last_scan"] = {"t": utcnow().isoformat(), "btc_regime_up": regime_ok(btc),
                                   "signal": sig.product_id if sig else None, "rsi": rs}
        if not sig or str(sig.bar_time) == self.state.get("last_signal_bar"): return
        p = self.md.product(sig.product_id)
        if p.get("status") != "online" or p.get("trading_disabled") or p.get("cancel_only"):
            self.event("SKIP", reason="product not tradable", pid=sig.product_id); return
        bid, ask = self.md.best_bid_ask(sig.product_id)
        price = min(sig.limit_price, bid)                               # never cross (post-only)
        price_s = floor_to(price, p["quote_increment"])
        quote = min(self.broker.available(self.cfg.quote_currency), self.cfg.max_position_usd)
        notional = quote * self.cfg.size_safety / (1 + self.cfg.maker_fee)
        size_s = floor_to(notional / float(price_s), p["base_increment"])
        notional = float(size_s) * float(price_s)
        if notional < float(p.get("quote_min_size") or 1) or float(size_s) < float(p.get("base_min_size") or 0):
            self.event("SKIP", reason="below minimum size", pid=sig.product_id, notional=notional); return
        if net_at_tp(notional, self.cfg) < self.cfg.min_net_profit_usd:
            self.event("SKIP", reason="TP would net < target", pid=sig.product_id, notional=notional, net=net_at_tp(notional, self.cfg)); return
        oid, err = self.broker.limit_buy_post_only(sig.product_id, size_s, price_s)
        self.state["last_signal_bar"] = str(sig.bar_time)
        if err: self.event("ENTRY_REJECTED", pid=sig.product_id, err=err); return
        self.state.update(phase="PENDING_ENTRY", pos={"pid": sig.product_id, "entry_oid": oid, "size": size_s, "limit": price_s,
                          "placed": time.time(), "signal_bar": str(sig.bar_time), "rsi": sig.rsi})
        self.event("ENTRY_PLACED", pid=sig.product_id, size=size_s, price=price_s, rsi=round(sig.rsi, 2), notional=round(notional, 2))

    def _pending(self):
        pos = self.state["pos"]; st = self.broker.order(pos["entry_oid"])
        expired = time.time() - pos["placed"] > self.cfg.entry_timeout_bars * self.cfg.bar_seconds
        if self.cfg.kill_file.exists() or expired or st["status"] in ("CANCELLED", "REJECTED"):
            if st["status"] == "OPEN": self.broker.cancel(pos["entry_oid"]); st = self.broker.order(pos["entry_oid"])
        if st["status"] == "OPEN": return
        p = self.md.product(pos["pid"])
        filled = float(floor_to(st["filled_size"], p["base_increment"]))
        if filled <= 0 or filled * st["avg_price"] < float(p.get("quote_min_size") or 1):
            self.event("ENTRY_NOT_FILLED", pid=pos["pid"], status=st["status"], filled=filled)
            self.state.update(phase="IDLE", pos=None); return
        pos.update(size=str(filled), entry_price=st["avg_price"], entry_fee=st["fees"], entry_time=utcnow().isoformat(), filled_at=time.time())
        tp = floor_to(st["avg_price"] * (1 + self.cfg.take_profit), p["quote_increment"])
        stop = floor_to(st["avg_price"] * (1 - self.cfg.stop_loss), p["quote_increment"])
        oid, err = self.broker.bracket_sell(pos["pid"], str(filled), tp, stop)
        pos.update(tp=tp, stop=stop, exit_oid=oid)
        self.state["phase"] = "IN_POSITION"
        self.event("ENTRY_FILLED", pid=pos["pid"], size=filled, price=st["avg_price"], tp=tp, stop=stop, exit_err=err)
        if err:   # could not protect the position -> flatten immediately
            self._flatten("PROTECT_FAILED")

    def _in_position(self):
        pos = self.state["pos"]
        if pos.get("exit_oid"):
            st = self.broker.order(pos["exit_oid"])
            if st["status"] == "FILLED":
                return self._close(st["avg_price"], st["fees"], st.get("exit_kind") or "BRACKET")
            if st["status"] in ("CANCELLED", "REJECTED"):
                pos["exit_oid"] = None
        bid, _ = self.md.best_bid_ask(pos["pid"])
        held = (time.time() - pos["filled_at"]) / self.cfg.bar_seconds
        if bid < float(pos["stop"]) * (1 - self.cfg.stop_watchdog_buffer): return self._flatten("SL_WATCHDOG")
        if held >= self.cfg.max_hold_bars: return self._flatten("TIME")
        if not pos.get("exit_oid"): return self._flatten("NO_EXIT_ORDER")
        pos["last_bid"] = bid

    def _flatten(self, reason):
        pos = self.state["pos"]
        if pos.get("exit_oid"):
            try: self.broker.cancel(pos["exit_oid"])
            except Exception as e: self.event("CANCEL_ERROR", err=str(e))
            st = self.broker.order(pos["exit_oid"])
            if st["status"] == "FILLED": return self._close(st["avg_price"], st["fees"], st.get("exit_kind") or "BRACKET")
        oid, err = self.broker.market_sell(pos["pid"], pos["size"])
        if err: self.event("FLATTEN_ERROR", err=err, reason=reason); return
        for _ in range(10):
            st = self.broker.order(oid)
            if st["status"] == "FILLED": break
            time.sleep(1)
        self._close(st["avg_price"], st["fees"], reason)

    def _close(self, exit_px, exit_fee, reason):
        pos = self.state["pos"]; size = float(pos["size"])
        pnl = size * exit_px - exit_fee - size * pos["entry_price"] - pos["entry_fee"]
        self._log_trade(dict(mode=self.mode, product_id=pos["pid"], signal_bar=pos["signal_bar"], entry_time=pos["entry_time"],
                             exit_time=utcnow().isoformat(), base_size=size, entry_price=pos["entry_price"], exit_price=exit_px,
                             entry_fee=round(pos["entry_fee"], 6), exit_fee=round(exit_fee, 6), pnl_usd=round(pnl, 4), exit_reason=reason))
        self._realize(pnl); self.event("EXIT", pid=pos["pid"], reason=reason, pnl=round(pnl, 4))
        self.state.update(phase="IDLE", pos=None)

    # ---------- reporting ----------
    def status(self) -> str:
        s = self.state; lines = [f"mode={self.mode} phase={s['phase']} halted={s['halted']} kill_file={self.cfg.kill_file.exists()}",
                                 f"realized total=${s['realized_total']:.2f} today=${s['daily'].get(today(), 0):.2f} trades={s['n_trades']}",
                                 f"quote available ({self.cfg.quote_currency}) = ${self.broker.available(self.cfg.quote_currency):.2f}"]
        if s.get("pos"):
            p = s["pos"]; lines.append(f"position: {json.dumps({k: p.get(k) for k in ('pid','size','limit','entry_price','tp','stop','entry_time')})}")
            try:
                bid, _ = self.md.best_bid_ask(p["pid"])
                if p.get("entry_price"):
                    u = float(p["size"]) * (bid * (1 - self.cfg.taker_fee) - p["entry_price"]) - p.get("entry_fee", 0)
                    lines.append(f"  bid={bid} unrealized(if market-sold now)=${u:.2f}")
            except Exception: pass
        if s.get("last_scan"): lines.append(f"last scan: {s['last_scan']}")
        if s.get("last_block"): lines.append(f"last block reason: {s['last_block']}")
        if self.trades_path.exists():
            df = pd.read_csv(self.trades_path)
            if len(df): lines.append(f"closed trades={len(df)} win%={100*(df.pnl_usd>0).mean():.0f} avg=${df.pnl_usd.mean():.3f} total=${df.pnl_usd.sum():.2f}")
        return "\n".join(lines)
