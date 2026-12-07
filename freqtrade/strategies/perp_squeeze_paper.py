#!/usr/bin/env python3
"""PAPER ONLY: 4h Bollinger-squeeze breakout, long + short, on Coinbase US perp-style futures (CDE, public market data).
No account, no API keys, no orders: this file only makes unauthenticated HTTP GETs to public market-data endpoints.
Rules (from ./EXPERIMENTS.md candidate 3, backtest "P4 perp 4h squeeze L/S"):
  4h bars; BB(20,2); bandwidth=(upper-lower)/mid; squeeze = bandwidth below its rolling-500 10% quantile at any of the prior 5 bars.
  LONG  when close > upper band after a squeeze; exit on 4h close < mid band; stop -5% (checked every poll).
  SHORT = same rule on inverted prices (1/price), i.e. close < lower band after a squeeze; exit close > mid; stop +5%.
  Entry at the next available price after the 4h close (taker). $200 paper, 3 slots, stake = free cash / free slots, 1x notional.
Costs: 0.10% fee + 0.03% slippage per side (0.13%); funding = public hourly funding_rate of the product (long pays +rate, short receives),
       falling back to a 20%/yr cost when the rate is missing. Contract rounding is NOT applied (logged only)."""
import json, os, sys, time, math, logging, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone, timedelta
for k in os.environ:
    if "API_KEY" in k.upper() or "API_SECRET" in k.upper(): sys.exit(f"REFUSING: credential-like env var set: {k}")
H = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(H, "config.json")))
assert CFG.get("dry_run") is True and not CFG.get("exchange", {}).get("key"), "paper only"
ROOTS = CFG["roots"]; WALLET = CFG["wallet"]; SLOTS = CFG["slots"]; FEE = CFG["fee"]; SLIP = CFG["slip"]; STOP = CFG["stop"]
FALLBACK_FUND_HOURLY = CFG["fallback_funding_apr"] / 8760
API = "https://api.coinbase.com/api/v3/brokerage/market"
STATE = os.path.join(H, "state.json"); TRADES = os.path.join(H, "trades.jsonl")
os.makedirs(os.path.join(H, "logs"), exist_ok=True)
logging.basicConfig(filename=os.path.join(H, "logs", "perp_squeeze.log"), level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger()

def get(path, params=None):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"User-Agent": "paper-perp-squeeze/1.0"})  # GET only, no auth header
    for attempt in range(6):   # public API is shared with 3 freqtrade bots on this IP: back off on 429/5xx
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 5: raise
            time.sleep(3 * 2 ** attempt)

def products():
    d = get("/products", {"product_type": "FUTURE", "limit": 500})
    out = {}
    for p in d.get("products", []):
        f = p.get("future_product_details", {}) or {}
        if p.get("product_venue") != "FCM" or "PERP" not in (f.get("contract_expiry_type", "") + p.get("display_name", "") + str(f.get("perpetual_details", ""))).upper() and not p["product_id"].endswith("20DEC30-CDE"):
            continue
        root = p["product_id"].split("-")[0]
        if root in ROOTS:
            fr = f.get("funding_rate")
            out[root] = dict(pid=p["product_id"], price=float(p.get("mid_market_price") or p.get("price") or 0), csize=float(f.get("contract_size") or 0),
                             funding=float(fr) if fr not in (None, "") else None)
    return out

def candles_1h(pid, hours=2100):
    end = int(time.time()); rows = {}
    while hours > 0:
        n = min(300, hours); start = end - n * 3600
        for c in get(f"/products/{pid}/candles", {"granularity": "ONE_HOUR", "start": start, "end": end}).get("candles", []):
            rows[int(c["start"])] = (float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"]))
        end = start; hours -= n; time.sleep(1.0)
    return sorted(rows.items())

def to4h(rows):
    b = {}
    for t, (o, h, l, c) in rows:
        k = t - t % 14400
        if k not in b: b[k] = [o, h, l, c, t]
        else:
            x = b[k]; x[1] = max(x[1], h); x[2] = min(x[2], l)
            if t >= x[4]: x[3] = c; x[4] = t
            if t < x[4] and False: pass
    now = int(time.time()); cur = now - now % 14400
    return [(k, v[0], v[1], v[2], v[3]) for k, v in sorted(b.items()) if k < cur]   # closed 4h bars only

def quantile(xs, q):
    s = sorted(xs); i = (len(s) - 1) * q; lo = math.floor(i); hi = math.ceil(i)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)

def signals(closes):
    """Return (entry, exit) for the LAST closed bar using the backtest definition."""
    n = len(closes)
    def bb(i):
        w = closes[i - 19:i + 1]; m = sum(w) / 20; sd = math.sqrt(sum((x - m) ** 2 for x in w) / 19); return m, m + 2 * sd, m - 2 * sd
    bw = [None] * n
    for i in range(19, n):
        m, u, l = bb(i); bw[i] = (u - l) / m
    thr = [None] * n
    for i in range(19, n):
        hist = [x for x in bw[max(0, i - 499):i + 1] if x is not None]
        if len(hist) >= 100: thr[i] = quantile(hist, 0.10)
    i = n - 1
    sq = any(bw[j] is not None and thr[j] is not None and bw[j] < thr[j] for j in range(i - 5, i))
    m, u, l = bb(i)
    return (sq and closes[i] > u), closes[i] < m

def load_state():
    if os.path.exists(STATE): return json.load(open(STATE))
    return dict(cash=WALLET, positions={}, last_bar=0, last_funding_hour=0, realized=0.0, fees=0.0, funding=0.0, trades=0, started=datetime.now(timezone.utc).isoformat())

def save(st):
    st["heartbeat"] = datetime.now(timezone.utc).isoformat(); tmp = STATE + ".tmp"; json.dump(st, open(tmp, "w"), indent=1); os.replace(tmp, STATE)

def close_pos(st, key, px_mid, reason):
    p = st["positions"].pop(key); side = p["side"]
    px = px_mid * (1 - SLIP) if side == "long" else px_mid * (1 + SLIP)
    gross = p["notional"] * ((px / p["entry"] - 1) if side == "long" else (p["entry"] / px - 1))   # short leg = long on 1/price, as in the backtest
    fee = (p["notional"] + gross) * FEE
    pnl = gross - fee; st["cash"] += p["notional"] + pnl; st["realized"] += pnl; st["fees"] += fee; st["trades"] += 1
    rec = dict(event="EXIT", key=key, side=side, reason=reason, entry=p["entry"], exit=px, notional=round(p["notional"], 4), pnl_after_exit_fee=round(pnl, 4),
               funding_paid=round(p.get("funding", 0.0), 4), entry_fee=round(p["entry_fee"], 4), opened=p["opened"], closed=datetime.now(timezone.utc).isoformat())
    open(TRADES, "a").write(json.dumps(rec) + "\n"); log.info("EXIT %s", rec)

def open_pos(st, key, root, side, px_mid, csize):
    free = SLOTS - len(st["positions"])
    if free <= 0: return
    stake = st["cash"] / free
    if stake < 1: return
    fee = stake * FEE; notional = stake - fee
    px = px_mid * (1 + SLIP) if side == "long" else px_mid * (1 - SLIP)
    st["cash"] -= stake; st["fees"] += fee
    stop = px * (1 - STOP) if side == "long" else px / (1 - STOP)
    st["positions"][key] = dict(root=root, side=side, entry=px, notional=notional, stop=stop, entry_fee=fee, funding=0.0, opened=datetime.now(timezone.utc).isoformat(),
                                contracts_if_real=(math.floor(notional / (csize * px)) if csize else None))
    rec = dict(event="ENTRY", key=key, side=side, entry=px, notional=round(notional, 4), stop=stop, contracts_if_real=st["positions"][key]["contracts_if_real"])
    open(TRADES, "a").write(json.dumps(rec) + "\n"); log.info("ENTRY %s", rec)

def equity(st, prices):
    e = st["cash"]
    for k, p in st["positions"].items():
        px = prices.get(p["root"]) or p["entry"]
        e += p["notional"] * (1 + ((px / p["entry"] - 1) if p["side"] == "long" else (p["entry"] / px - 1)))
    return e

def main():
    st = load_state(); log.info("start PAPER perp squeeze; roots=%s wallet=%s state cash=%.2f", ROOTS, WALLET, st["cash"])
    while True:
        try:
            P = products(); prices = {r: v["price"] for r, v in P.items() if v["price"] > 0}
            # stops (every poll, on mid price)
            for key in list(st["positions"]):
                p = st["positions"][key]; px = prices.get(p["root"])
                if px and ((p["side"] == "long" and px <= p["stop"]) or (p["side"] == "short" and px >= p["stop"])):
                    close_pos(st, key, px, "stop5")
            # hourly funding
            hr = int(time.time()) // 3600
            if hr > st["last_funding_hour"]:
                if st["last_funding_hour"]:
                    for key, p in st["positions"].items():
                        r = P.get(p["root"], {}).get("funding")
                        amt = p["notional"] * (r if r is not None else FALLBACK_FUND_HOURLY) * (1 if p["side"] == "long" else -1)
                        if r is None: amt = abs(p["notional"] * FALLBACK_FUND_HOURLY)
                        p["funding"] += amt; st["cash"] -= amt; st["funding"] += amt
                st["last_funding_hour"] = hr
            # 4h bar close processing
            now = int(time.time()); bar = now - now % 14400
            if bar > st["last_bar"] and now - bar >= 90:
                for root in ROOTS:
                    if root not in P: log.warning("no public perp product for %s", root); continue
                    bars = to4h(candles_1h(P[root]["pid"]))
                    if len(bars) < 130: log.warning("%s only %d 4h bars", root, len(bars)); continue
                    closes = [b[4] for b in bars]
                    lent, lext = signals(closes); sent, sext = signals([1 / c for c in closes])
                    px = prices.get(root) or closes[-1]
                    if f"{root}:long" in st["positions"] and lext: close_pos(st, f"{root}:long", px, "exit_mid")
                    if f"{root}:short" in st["positions"] and sext: close_pos(st, f"{root}:short", px, "exit_mid")
                    if lent and f"{root}:long" not in st["positions"]: open_pos(st, f"{root}:long", root, "long", px, P[root]["csize"])
                    if sent and f"{root}:short" not in st["positions"]: open_pos(st, f"{root}:short", root, "short", px, P[root]["csize"])
                    log.info("bar %s %s close=%.6g long_entry=%s long_exit=%s short_entry=%s short_exit=%s", datetime.fromtimestamp(bars[-1][0], timezone.utc).isoformat(), root, closes[-1], lent, lext, sent, sext)
                st["last_bar"] = bar
            st["equity"] = round(equity(st, prices), 4); save(st)
            log.info("heartbeat equity=%.2f cash=%.2f open=%d trades=%d realized=%.2f fees=%.2f funding=%.4f", st["equity"], st["cash"], len(st["positions"]), st["trades"], st["realized"], st["fees"], st["funding"])
        except Exception as e:
            log.error("ERROR %r", e)
        time.sleep(60)

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "status":
        st = load_state(); print(json.dumps({k: st.get(k) for k in ("heartbeat", "equity", "cash", "trades", "realized", "fees", "funding", "positions")}, indent=1)); sys.exit()
    main()
