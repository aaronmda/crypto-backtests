#!/usr/bin/env python3
"""PAPER ONLY: 1h ATR-scaled wick catcher, long + short, on Coinbase US perp-style futures (CDE) public market data.
No account, no API keys, no orders: only unauthenticated HTTP GETs to public market-data endpoints. Simulated fills only.
Rules (BACKTEST perp_atrwick.py k=4 m=3 mh=48 fl=1%, 3 slots: Y1 +$101.56 / Y2 +$78.46 / held-out Y3 +$76.30 on $200, 32% days):
  After every closed 1h bar: a simulated post-only bid rests at close*(1-disc) for the next hour, disc=max(4*ATR%(24), 1%).
  Fill if the next 1h candle's low trades THROUGH the bid (price = min(bid, next open)). TP = fill*(1+3*ATR%) (maker), must
  trade through on a later bar; time stop 48 bars at that bar's close (taker + slippage); no price stop.
  SHORT side = identical rules on inverted prices (1/price), exactly as in the backtest (offer above, TP below).
  $200 paper, 3 slots, margin = free cash / free slots, notional = leverage x margin (2x since 2026-11-30; 1x before). Liquidation
  approx: if a bar's adverse extreme reaches 0.9/lev from entry the whole margin is lost. BACKTEST perp_lev.py 3 slots 2x, compounding:
  Y1 $200->$343.11, Y2 ->$266.79, held-out Y3 ->$391.68, 0 liquidations, pessimistic DD 40-45% (1x: ->$274/$239/$294, DD 21-23%). Fees 0.10%/side + 0.03% slippage on taker exits.
  Funding: public hourly funding_rate (long pays +rate, short receives); 20%/yr cost if missing. No contract rounding."""
import json, os, sys, time, math, logging, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone
for k in os.environ:
    if "API_KEY" in k.upper() or "API_SECRET" in k.upper(): sys.exit(f"REFUSING: credential-like env var set: {k}")
H = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(H, "config.json")))
assert CFG.get("dry_run") is True and not CFG.get("exchange", {}).get("key"), "paper only"
ROOTS = CFG["roots"]; WALLET = CFG["wallet"]; SLOTS = CFG["slots"]; FEE = CFG["fee"]; SLIP = CFG["slip"]
K = CFG["k_atr"]; M = CFG["m_tp_atr"]; MH = CFG["max_hold_bars"]; FL = CFG["floor"]; FB_FUND = CFG["fallback_funding_apr"] / 8760
LEV = float(CFG.get("leverage", 1.0)); LIQF = float(CFG.get("liq_frac", 0.9))   # 2026-11-30: margin = cash/free slots, notional = LEV x margin
API = "https://api.coinbase.com/api/v3/brokerage/market"
STATE = os.path.join(H, "state.json"); TRADES = os.path.join(H, "trades.jsonl")
os.makedirs(os.path.join(H, "logs"), exist_ok=True)
logging.basicConfig(filename=os.path.join(H, "logs", "perp_atrwick.log"), level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger()
now_iso = lambda: datetime.now(timezone.utc).isoformat()

def get(path, params=None):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"User-Agent": "paper-perp-atrwick/1.0"})  # GET only, no auth header
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=20) as r: return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 5: raise
            time.sleep(3 * 2 ** attempt)

def products():
    out = {}
    for p in get("/products", {"product_type": "FUTURE", "limit": 500}).get("products", []):
        if p.get("product_venue") != "FCM" or not p["product_id"].endswith("20DEC30-CDE"): continue
        root = p["product_id"].split("-")[0]
        if root in ROOTS:
            f = p.get("future_product_details", {}) or {}; fr = f.get("funding_rate")
            out[root] = dict(pid=p["product_id"], price=float(p.get("mid_market_price") or p.get("price") or 0),
                             funding=float(fr) if fr not in (None, "") else None)
    return out

def candles(pid):
    end = int(time.time()); start = end - 300 * 3600
    rows = {int(c["start"]): (float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"]))
            for c in get(f"/products/{pid}/candles", {"granularity": "ONE_HOUR", "start": start, "end": end}).get("candles", [])}
    cur = end - end % 3600
    return [(t,) + rows[t] for t in sorted(rows) if t < cur]   # closed 1h bars only

def invert(b): return [(t, 1 / o, 1 / l, 1 / h, 1 / c) for t, o, h, l, c in b]

def atrp(b, n=24):
    """ATR% like ind.atr (Wilder RMA, pandas ewm alpha=1/n adjust=False seeded with first TR)."""
    a = None; out = []
    for i, (t, o, h, l, c) in enumerate(b):
        tr = h - l if i == 0 else max(h - l, abs(h - b[i - 1][4]), abs(l - b[i - 1][4]))
        a = tr if a is None else a + (tr - a) / n
        out.append(a / c)
    return out

def load():
    if os.path.exists(STATE): return json.load(open(STATE))
    return dict(cash=WALLET, positions={}, last_bar=0, last_funding_hour=0, cooldown={}, realized=0.0, fees=0.0, funding=0.0, trades=0, started=now_iso())

def save(st):
    st["heartbeat"] = now_iso(); tmp = STATE + ".tmp"; json.dump(st, open(tmp, "w"), indent=1); os.replace(tmp, STATE)

def rec(ev):
    open(TRADES, "a").write(json.dumps(ev) + "\n"); log.info("%s %s", ev["event"], ev)

def close_pos(st, key, px, reason, bar_t):
    """px is in the position's own price space (inverted for shorts). r mirrors the backtest: (ex/px)*(1-fee)/(1+fee)-1."""
    p = st["positions"].pop(key)
    r = (px / p["entry"]) * (1 - FEE) / (1 + FEE) - 1
    stake = p["stake"]; lev = p.get("lev", 1.0)
    pnl = -stake if reason == "liquidated" else stake * lev * r      # liquidation: whole margin lost (as backtest perp_lev.py)
    st["cash"] += stake + pnl; st["realized"] += pnl; st["fees"] += stake * lev * (FEE + (px / p["entry"]) * FEE); st["trades"] += 1
    st["cooldown"][key] = bar_t
    real = lambda x: x if p["side"] == "long" else 1 / x
    rec(dict(event="EXIT", key=key, side=p["side"], reason=reason, entry=real(p["entry"]), exit=real(px), stake=round(stake, 4), lev=lev, ret_pct=round(100 * r * lev, 3),
             pnl=round(pnl, 4), funding_paid=round(p["funding"], 4), opened=p["opened"], closed=now_iso(), bar=datetime.fromtimestamp(bar_t, timezone.utc).isoformat()))

def step_pair(st, root, side, bars):
    key = f"{root}:{side}"; b = bars if side == "long" else invert(bars)
    if len(b) < 60: return
    ap = atrp(b); t, o, h, l, c = b[-1]
    p = st["positions"].get(key)
    if p:   # exits on the bar that just closed
        lev = p.get("lev", 1.0)
        if lev > 1 and l <= p["entry"] * (1 - LIQF / lev): close_pos(st, key, p["entry"] * (1 - LIQF / lev), "liquidated", t)
        elif t > p["fill_bar"] and h > p["tp"]: close_pos(st, key, p["tp"], "tp", t)
        elif (t - p["fill_bar"]) // 3600 >= MH: close_pos(st, key, c * (1 - SLIP), "time48h", t)
        return
    if t <= st["cooldown"].get(key, 0) + 3600: return     # backtest: next order is placed on the bar after the exit bar
    prev_c = b[-2][4]; d = max(K * ap[-2], FL)
    limit = min(prev_c * (1 - d), o)
    if l < limit:
        free = SLOTS - len(st["positions"])
        if free <= 0: log.info("fill skipped (no free slot) %s %s", key, limit); return
        stake = st["cash"] / free
        if stake < 1: return
        st["cash"] -= stake
        st["positions"][key] = dict(root=root, side=side, entry=limit, stake=stake, lev=LEV, tp=limit * (1 + M * ap[-2]), fill_bar=t, funding=0.0, opened=now_iso())
        real = (lambda x: x) if side == "long" else (lambda x: 1 / x)
        rec(dict(event="ENTRY", key=key, side=side, entry=real(limit), tp=real(limit * (1 + M * ap[-2])), disc_pct=round(100 * d, 3), stake=round(stake, 4), lev=LEV,
                 bar=datetime.fromtimestamp(t, timezone.utc).isoformat()))

def main():
    st = load(); log.info("start PAPER perp ATR-wick L/S lev=%sx; roots=%s wallet=%s cash=%.2f", LEV, ROOTS, WALLET, st["cash"])
    while True:
        try:
            P = products(); prices = {r: v["price"] for r, v in P.items() if v["price"] > 0}
            hr = int(time.time()) // 3600
            if hr > st["last_funding_hour"]:
                if st["last_funding_hour"]:
                    for key, p in st["positions"].items():
                        r = P.get(p["root"], {}).get("funding")
                        n_ = p["stake"] * p.get("lev", 1.0); amt = abs(n_ * FB_FUND) if r is None else n_ * r * (1 if p["side"] == "long" else -1)
                        p["funding"] += amt; st["cash"] -= amt; st["funding"] += amt
                st["last_funding_hour"] = hr
            now = int(time.time()); bar = now - now % 3600
            if bar > st["last_bar"] and now - bar >= 60:
                info = []
                for root in ROOTS:
                    if root not in P: log.warning("no public perp product for %s", root); continue
                    bars = candles(P[root]["pid"]); time.sleep(0.5)
                    if not bars or bars[-1][0] != bar - 3600: log.warning("%s last closed bar missing (%s)", root, bars[-1][0] if bars else None); continue
                    for side in ("long", "short"): step_pair(st, root, side, bars)
                    ap = atrp(bars)[-1]; c = bars[-1][4]
                    info.append(f"{root} c={c:.6g} bid={c*(1-max(K*ap,FL)):.6g} offer={c/(1-max(K*atrp(invert(bars))[-1],FL)):.6g}")
                log.info("bar %s next-hour simulated orders: %s", datetime.fromtimestamp(bar - 3600, timezone.utc).isoformat(), "; ".join(info))
                st["last_bar"] = bar
            eq = st["cash"]
            for p in st["positions"].values():
                px = prices.get(p["root"])
                if px: eq += p["stake"] + p["stake"] * p.get("lev", 1.0) * ((px if p["side"] == "long" else 1 / px) / p["entry"] - 1)
                else: eq += p["stake"]
            st["equity"] = round(eq, 4); save(st)
            log.info("heartbeat equity=%.2f cash=%.2f open=%d trades=%d realized=%.2f fees=%.2f funding=%.4f", eq, st["cash"], len(st["positions"]), st["trades"], st["realized"], st["fees"], st["funding"])
        except Exception as e:
            log.error("ERROR %r", e)
        time.sleep(60)

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "status":
        st = load(); print(json.dumps({k: st.get(k) for k in ("heartbeat", "equity", "cash", "trades", "realized", "fees", "funding", "positions")}, indent=1)); sys.exit()
    main()
