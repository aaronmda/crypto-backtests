#!/usr/bin/env python3
"""PAPER ONLY: daily SMA-50 long/short trend timing on Coinbase US perp-style futures (CDE) public market data.
No account, no API keys, no orders: only unauthenticated HTTP GETs to public market-data endpoints. Simulated fills only.

Frozen rule (replace_wick PREDECLARE, Y2-selected among 12 predeclared daily timing rules):
  After every closed UTC daily bar, for BIP/ETP/SLP (BTC/ETH/SOL): long if close > SMA(50), else short.
  Trade at the NEXT day's open, taker 0.10% + 0.03% slip. No mid-hold rebalance (no fee while the side stays).
  $200 paper, 3-coin basket, each new position sized at equity/3 (cash-limited), 1x, no price stop, no time stop.
  Public hourly funding_rate (long pays +rate, short receives); 20%/yr fallback if missing.

BACKTEST (Coinbase spot daily + Binance Vision 8h funding as proxy; engine.py compounder; Nov 2026 funding unpublished=0):
  Y2 $200 -> $274.96 (MTM DD 26.8%, 1y ruin 0.0%); held-out Y3 $200 -> $326.73 (MTM DD 28.7%, ruin 0.0%).
  Beats wick_alts Y3 compounded $233.68; Y3 corr vs paper-premove-growth daily returns = -0.108.
Live data is Coinbase perp daily candles + Coinbase hourly funding (same public feed as paper-perp-atrwick). Labeled basis vs the backtest.
First entry/exit is deferred to the next UTC midnight + 60s so fills happen at a real daily open (no mid-session catch-up).
"""
import json, os, sys, time, logging, urllib.request, urllib.parse, urllib.error, statistics
from datetime import datetime, timezone, timedelta

for k in os.environ:
    if "API_KEY" in k.upper() or "API_SECRET" in k.upper():
        sys.exit(f"REFUSING: credential-like env var set: {k}")

H = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(H, "config.json")))
assert CFG.get("dry_run") is True and not CFG.get("exchange", {}).get("key"), "paper only"
ROOTS = list(CFG["roots"])
WALLET = float(CFG["wallet"])
N = int(CFG["n_basket"])
SMA_N = int(CFG["sma_n"])
FEE = float(CFG["fee"])
SLIP = float(CFG["slip"])
FB_FUND = float(CFG["fallback_funding_apr"]) / 8760
MIN_STAKE = float(CFG.get("min_stake", 1.0))
API = "https://api.coinbase.com/api/v3/brokerage/market"
STATE = os.path.join(H, "state.json")
TRADES = os.path.join(H, "trades.jsonl")
os.makedirs(os.path.join(H, "logs"), exist_ok=True)
logging.basicConfig(filename=os.path.join(H, "logs", "daily_sma50.log"),
                    level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger()
now_iso = lambda: datetime.now(timezone.utc).isoformat()


def get(path, params=None):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"User-Agent": "paper-daily-sma50/1.0"})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 5:
                raise
            time.sleep(3 * 2 ** attempt)


def products():
    out = {}
    for p in get("/products", {"product_type": "FUTURE", "limit": 500}).get("products", []):
        if p.get("product_venue") != "FCM" or not p["product_id"].endswith("20DEC30-CDE"):
            continue
        root = p["product_id"].split("-")[0]
        if root in ROOTS:
            f = p.get("future_product_details", {}) or {}
            fr = f.get("funding_rate")
            out[root] = dict(
                pid=p["product_id"],
                price=float(p.get("mid_market_price") or p.get("price") or 0),
                funding=float(fr) if fr not in (None, "") else None,
            )
    return out


def daily_candles(pid):
    """Closed UTC daily bars, oldest first. Tries ONE_DAY, falls back to aggregating ONE_HOUR."""
    end = int(time.time())
    start = end - 90 * 86400
    rows = get(f"/products/{pid}/candles", {"granularity": "ONE_DAY", "start": start, "end": end}).get("candles", [])
    cur_day = end - end % 86400
    bars = []
    for c in rows:
        t = int(c["start"])
        if t < cur_day:
            bars.append((t, float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"])))
    bars.sort()
    if len(bars) >= SMA_N + 2:
        return bars
    # fallback: aggregate closed hourly bars into UTC days
    hstart = end - 90 * 86400
    hrows = {int(c["start"]): (float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"]))
             for c in get(f"/products/{pid}/candles", {"granularity": "ONE_HOUR", "start": hstart, "end": end}).get("candles", [])}
    by = {}
    for t in sorted(hrows):
        if t >= cur_day:
            continue
        day = t - t % 86400
        o, h, l, c = hrows[t]
        if day not in by:
            by[day] = [o, h, l, c]
        else:
            by[day][1] = max(by[day][1], h)
            by[day][2] = min(by[day][2], l)
            by[day][3] = c
    return [(d, *by[d]) for d in sorted(by)]


def sma_signal(closes, n=SMA_N):
    if len(closes) < n:
        return 0
    m = sum(closes[-n:]) / n
    c = closes[-1]
    if c > m:
        return 1
    if c < m:
        return -1
    return 0


def load():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return dict(cash=WALLET, positions={}, last_day=0, last_funding_hour=0,
                realized=0.0, fees=0.0, funding=0.0, trades=0, started=now_iso(),
                signals={}, equity=WALLET)


def save(st):
    st["heartbeat"] = now_iso()
    tmp = STATE + ".tmp"
    json.dump(st, open(tmp, "w"), indent=1)
    os.replace(tmp, STATE)


def rec(ev):
    open(TRADES, "a").write(json.dumps(ev) + "\n")
    log.info("%s %s", ev["event"], ev)


def mark_eq(st, prices):
    eq = st["cash"]
    for p in st["positions"].values():
        px = prices.get(p["root"])
        if not px:
            eq += p["stake"]
            continue
        if p["side"] == 1:
            unrl = px / p["entry"] - 1.0
        else:
            unrl = p["entry"] / px - 1.0 if px else 0.0
        # funding already taken from cash (hourly), like atrwick
        eq += p["stake"] * (1.0 + unrl)
    return eq


def close_pos(st, root, px, reason, day_t):
    p = st["positions"].pop(root)
    side = p["side"]
    if side == 1:
        x = px * (1.0 - SLIP)
        ret = (x * (1.0 - FEE)) / (p["entry"] * (1.0 + FEE)) - 1.0
    else:
        x = px * (1.0 + SLIP)
        ret = (p["entry"] * (1.0 - FEE) - x * (1.0 + FEE)) / p["entry"]
    pnl = p["stake"] * ret
    st["cash"] += p["stake"] + pnl
    st["realized"] += pnl
    st["fees"] += p["stake"] * (FEE + FEE)  # both legs, approx
    st["trades"] += 1
    rec(dict(event="EXIT", root=root, side=side, reason=reason,
             entry=p["entry"], exit=x, stake=round(p["stake"], 4),
             ret_pct=round(100 * ret, 3), pnl=round(pnl, 4),
             funding_paid=round(p.get("funding", 0.0), 4),
             opened=p["opened"], closed=now_iso(),
             day=datetime.fromtimestamp(day_t, timezone.utc).isoformat()))
    return ret, pnl


def open_pos(st, root, side, px, equity_ref):
    entry = px * (1.0 + SLIP) if side == 1 else px * (1.0 - SLIP)
    st_amt = min(equity_ref / float(N), st["cash"])
    if st_amt < MIN_STAKE:
        return
    st["cash"] -= st_amt
    st["positions"][root] = dict(root=root, side=side, entry=entry, stake=st_amt,
                                 funding=0.0, opened=now_iso(), fill_day=int(time.time()) // 86400 * 86400)
    rec(dict(event="ENTRY", root=root, side=side, entry=entry, stake=round(st_amt, 4),
             equity_ref=round(equity_ref, 4),
             day=datetime.fromtimestamp(st["positions"][root]["fill_day"], timezone.utc).isoformat()))


def process_day(st, P, bars_by_root, day_open_t, opens):
    """day_open_t is the 00:00 UTC timestamp of the new day. Signal is from the just-closed prior day."""
    signals = {}
    for root in ROOTS:
        bars = bars_by_root.get(root) or []
        closes = [c for (_, _, _, _, c) in bars]
        sig = sma_signal(closes)
        sma = (sum(closes[-SMA_N:]) / SMA_N) if len(closes) >= SMA_N else None
        last_c = closes[-1] if closes else None
        signals[root] = dict(side=sig, sma=sma, close=last_c, n=len(closes),
                             last_bar=bars[-1][0] if bars else None)
    st["signals"] = signals

    # exits first
    for root, p in list(st["positions"].items()):
        tgt = signals.get(root, {}).get("side", 0)
        if tgt == 0 or tgt == p["side"]:
            continue
        px = opens.get(root)
        if not px:
            log.warning("no open to exit %s; holding", root)
            continue
        close_pos(st, root, px, "signal", day_open_t)

    # equity after exits, remaining marked at the open
    eq = st["cash"]
    for p in st["positions"].values():
        px = opens.get(p["root"]) or P.get(p["root"], {}).get("price")
        if not px:
            eq += p["stake"]
            continue
        unrl = (px / p["entry"] - 1.0) if p["side"] == 1 else (p["entry"] / px - 1.0)
        eq += p["stake"] * (1.0 + unrl)

    for root in ROOTS:
        if root in st["positions"]:
            continue
        tgt = signals.get(root, {}).get("side", 0)
        if tgt == 0:
            continue
        px = opens.get(root)
        if not px:
            log.warning("no open to enter %s", root)
            continue
        open_pos(st, root, tgt, px, eq)

    st["last_day"] = day_open_t
    log.info("daily decision day=%s signals=%s cash=%.2f open=%s",
             datetime.fromtimestamp(day_open_t, timezone.utc).date().isoformat(),
             {r: signals[r]["side"] for r in signals}, st["cash"], list(st["positions"]))


def main():
    st = load()
    log.info("start PAPER daily SMA%d L/S roots=%s wallet=%s cash=%.2f", SMA_N, ROOTS, WALLET, st["cash"])
    while True:
        try:
            P = products()
            prices = {r: v["price"] for r, v in P.items() if v["price"] > 0}

            # hourly funding, same convention as paper-perp-atrwick
            hr = int(time.time()) // 3600
            if hr > st.get("last_funding_hour", 0):
                if st.get("last_funding_hour", 0):
                    for p in st["positions"].values():
                        r = P.get(p["root"], {}).get("funding")
                        n_ = p["stake"]
                        amt = abs(n_ * FB_FUND) if r is None else n_ * r * (1 if p["side"] == 1 else -1)
                        p["funding"] = p.get("funding", 0.0) + amt
                        st["cash"] -= amt
                        st["funding"] += amt
                st["last_funding_hour"] = hr

            now = int(time.time())
            day = now - now % 86400  # 00:00 UTC of the current day
            # Do not catch up mid-session: first start (or a restart after midnight+5min)
            # waits for the next UTC open so fills match the backtest (next-day open).
            if st.get("last_day", 0) == 0 and now - day > 300:
                st["last_day"] = day
                log.info("startup mid-session at %s; defer first decision to next UTC midnight (no catch-up fills)",
                         datetime.now(timezone.utc).isoformat())
            if day > st.get("last_day", 0) and now - day >= 60:
                bars_by_root = {}
                opens = {}
                for root in ROOTS:
                    if root not in P:
                        log.warning("no public perp product for %s", root)
                        continue
                    bars = daily_candles(P[root]["pid"])
                    time.sleep(0.4)
                    bars_by_root[root] = bars
                    # new day's open: forming daily bar, or mid if API omits it
                    try:
                        raw = get(f"/products/{P[root]['pid']}/candles",
                                  {"granularity": "ONE_DAY", "start": day, "end": now + 60}).get("candles", [])
                        todays = [c for c in raw if int(c["start"]) == day]
                        if todays:
                            opens[root] = float(todays[0]["open"])
                    except Exception as e:
                        log.warning("open fetch %s: %r", root, e)
                    if root not in opens:
                        opens[root] = prices.get(root)
                process_day(st, P, bars_by_root, day, opens)

            st["equity"] = round(mark_eq(st, prices), 4)
            save(st)
            log.info("heartbeat equity=%.2f cash=%.2f open=%d trades=%d realized=%.2f fees=%.2f funding=%.4f",
                     st["equity"], st["cash"], len(st["positions"]), st["trades"], st["realized"], st["fees"], st["funding"])
        except Exception as e:
            log.error("ERROR %r", e)
        time.sleep(60)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "status":
        st = load()
        keys = ("heartbeat", "equity", "cash", "trades", "realized", "fees", "funding", "last_day", "signals", "positions")
        print(json.dumps({k: st.get(k) for k in keys}, indent=1))
        sys.exit()
    main()
