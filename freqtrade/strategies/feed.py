#!/usr/bin/env python3
"""PAPER ONLY shared market-data collector (public data, no keys, no orders). One process per exchange:
  feed.py coinbase  -> data/coinbase_1h.sqlite  (Coinbase Advanced Trade public WS 'candles' 5m -> provisional 1h bars;
                       finalized each hour from Coinbase Exchange public REST 1h candles = same source as the bots/backtests;
                       + Binance Vision public 1h klines (taker flow) as aux for the premove-style models)
  feed.py kraken    -> data/kraken_1h.sqlite    (Kraken WS v2 public 'ohlc' interval 60; a bar is final once a later bar
                       has started; REST OHLC backfill on start/reconnect gaps; rotating REST verification)
Both also refresh daily (1d) candles from public REST once a day. Bots read via feeds/feedstore.py (read-only)."""
import asyncio, json, os, sys, time, sqlite3, logging, random, threading, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone, timedelta
for k in os.environ:
    if "API_KEY" in k.upper() or "API_SECRET" in k.upper(): sys.exit(f"REFUSING: credential-like env var set: {k}")
import websockets
EX = sys.argv[1]; assert EX in ("coinbase", "kraken")
H = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(os.path.dirname(H), "data"); os.makedirs(DATA, exist_ok=True)
DB = os.path.join(DATA, f"{EX}_1h.sqlite"); STATUS = os.path.join(DATA, f"{EX}_feed_status.json"); LASTBAR = os.path.join(DATA, f"{EX}_lastbar.touch")
os.makedirs(os.path.join(H, "logs"), exist_ok=True)
logging.basicConfig(filename=os.path.join(H, "logs", f"feed_{EX}.log"), level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger()
KEEP_H = 3000          # hourly bars kept per pair (~125 days)
HIST_H = 1100          # backfill depth for new pairs
STABLE = {'USDT','USDC','DAI','PYUSD','EURC','GUSD','PAX','USDS','FDUSD','TUSD','RLUSD','EURQ','USD1','USDG','EUR','GBP','CAD','AUD','CHF','JPY','USDQ','USDR','EURR','UST','BUSD','USDP','EURT','GYEN','USDD','USDE','SOFID','EUROP'}
CB = "https://api.exchange.coinbase.com"; BN = "https://data-api.binance.vision/api/v3"; KR = "https://api.kraken.com/0/public"
st = dict(exchange=EX, started=datetime.now(timezone.utc).isoformat(), ws_msgs=0, ws_connects=0, last_ws_msg=None, rest_calls=0, rest_errors=0,
          last_final_bar=None, pairs=0, verify_checked=0, verify_mismatch=0, last_daily=None, aux_pairs=0)

def db():
    c = sqlite3.connect(DB, timeout=30, check_same_thread=False); c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA synchronous=NORMAL")
    c.execute("CREATE TABLE IF NOT EXISTS candles(pair TEXT, t INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, src TEXT, final INTEGER, PRIMARY KEY(pair,t))")
    c.execute("CREATE TABLE IF NOT EXISTS candles_1d(pair TEXT, t INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY(pair,t))")
    c.execute("CREATE TABLE IF NOT EXISTS aux_bn(pair TEXT, t INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, qv REAL, n REAL, tbv REAL, tbqv REAL, PRIMARY KEY(pair,t))")
    c.execute("CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)")
    return c
CON = db(); LOCK = threading.RLock()
def meta_set(k, v):
    with LOCK: CON.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, json.dumps(v))); CON.commit()
_last_status = [0.0]
def maybe_status():
    if time.time() - _last_status[0] > 30: write_status()
def write_status():
    _last_status[0] = time.time(); st["heartbeat"] = datetime.now(timezone.utc).isoformat(); tmp = STATUS + ".tmp"; json.dump(st, open(tmp, "w"), indent=1); os.replace(tmp, STATUS)
    meta_set("status", st)

def get(url, params=None, tries=5):
    u = url + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(u, headers={"User-Agent": f"paper-feed-{EX}/1.0"})   # GET only, no auth
    for a in range(tries):
        try:
            st["rest_calls"] += 1
            with urllib.request.urlopen(req, timeout=20) as r: return json.loads(r.read())
        except urllib.error.HTTPError as e:
            st["rest_errors"] += 1
            if e.code not in (429, 500, 502, 503, 504) or a == tries - 1: raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            st["rest_errors"] += 1
            if a == tries - 1: raise
        time.sleep(2 * 2 ** a)

def upsert(rows, final, src):
    """rows: (pair,t,o,h,l,c,v). Final rows overwrite anything; provisional rows never overwrite a final row."""
    if not rows: return
    with LOCK: _upsert(rows, final, src)
def _upsert(rows, final, src):
    if final:
        CON.executemany("INSERT OR REPLACE INTO candles VALUES(?,?,?,?,?,?,?,?,1)", [r + (src,) for r in rows])
    else:
        CON.executemany("INSERT INTO candles VALUES(?,?,?,?,?,?,?,?,0) ON CONFLICT(pair,t) DO UPDATE SET o=excluded.o,h=excluded.h,l=excluded.l,c=excluded.c,v=excluded.v,src=excluded.src WHERE candles.final=0",
                        [r + (src,) for r in rows])
    CON.commit()
def last_final(pair):
    with LOCK: r = CON.execute("SELECT MAX(t) FROM candles WHERE pair=? AND final=1", (pair,)).fetchone()
    return r[0]
def prune():
    cut = int(time.time()) - KEEP_H * 3600
    with LOCK: CON.execute("DELETE FROM candles WHERE t<?", (cut,)); CON.execute("DELETE FROM aux_bn WHERE t<?", (cut,)); CON.commit()
def closed_bar_start(): return (int(time.time()) // 3600 - 1) * 3600

# ---------------- Coinbase ----------------
def cb_products():
    ps = sorted(p["id"] for p in get(CB + "/products") if p["quote_currency"] == "USD" and p["status"] == "online"
                and not p.get("trading_disabled") and p["base_currency"] not in STABLE)
    return ps
def cb_rest_1h(pair, start, end):
    rows = []; t = start
    while t < end:
        e = min(t + 300 * 3600, end)
        r = get(f"{CB}/products/{pair}/candles", dict(granularity=3600, start=datetime.fromtimestamp(t, timezone.utc).isoformat(), end=datetime.fromtimestamp(e, timezone.utc).isoformat()))
        rows += r; t = e; time.sleep(0.15)
    cb = closed_bar_start()
    return [(pair, int(x[0]), float(x[3]), float(x[2]), float(x[1]), float(x[4]), float(x[5])) for x in rows if int(x[0]) <= cb]
def cb_rest_1d(pair):
    end = int(time.time()) // 86400 * 86400; rows = []
    for k in (2, 1):
        s = end - k * 300 * 86400; e = s + 300 * 86400
        rows += get(f"{CB}/products/{pair}/candles", dict(granularity=86400, start=datetime.fromtimestamp(s, timezone.utc).isoformat(), end=datetime.fromtimestamp(e, timezone.utc).isoformat())); time.sleep(0.15)
    return [(pair, int(x[0]), float(x[3]), float(x[2]), float(x[1]), float(x[4]), float(x[5])) for x in rows if int(x[0]) < end]
def bn_symbols():
    info = get(f"{BN}/exchangeInfo", dict(permissions="SPOT"))
    return {x["symbol"] for x in info["symbols"] if x["status"] == "TRADING" and x["quoteAsset"] == "USDT"}
def bn_klines(pair, sym, start_s):
    rows = []; t = start_s * 1000
    while True:
        k = get(f"{BN}/klines", dict(symbol=sym, interval="1h", startTime=t, limit=1000))
        if not k: break
        rows += k; t = k[-1][0] + 3600000
        if len(k) < 1000: break
        time.sleep(0.1)
    cb = closed_bar_start()
    return [(pair, int(x[0]) // 1000, float(x[1]), float(x[2]), float(x[3]), float(x[4]), float(x[5]), float(x[7]), float(x[8]), float(x[9]), float(x[10])) for x in rows if int(x[0]) // 1000 <= cb]

class CBWS:
    """5m candles -> provisional hourly bars."""
    def __init__(self): self.c5 = {}   # pair -> {start5: (o,h,l,c,v)}
    def on(self, m):
        for ev in m.get("events", []):
            for c in ev.get("candles", []):
                p = c["product_id"]; s = int(c["start"])
                self.c5.setdefault(p, {})[s] = (float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"]), float(c["volume"]))
    def flush(self):
        rows = []; now = int(time.time()); cut = now - 3 * 3600
        for p, d in self.c5.items():
            for s in [s for s in d if s < cut]: del d[s]
            hrs = {}
            for s, v in d.items(): hrs.setdefault(s // 3600 * 3600, []).append((s, v))
            for hs, lst in hrs.items():
                lst.sort(); o = lst[0][1][0]; h = max(x[1][1] for x in lst); l = min(x[1][2] for x in lst); c = lst[-1][1][3]; v = sum(x[1][4] for x in lst)
                rows.append((p, hs, o, h, l, c, v))
        upsert(rows, False, "ws5m")

async def cb_ws_loop(state):
    while True:
        try:
            async with websockets.connect("wss://advanced-trade-ws.coinbase.com", max_size=2**26, ping_interval=20) as w:
                st["ws_connects"] += 1; prods = state["prods"]
                for i in range(0, len(prods), 100):
                    await w.send(json.dumps({"type": "subscribe", "product_ids": prods[i:i + 100], "channel": "candles"}))
                await w.send(json.dumps({"type": "subscribe", "channel": "heartbeats"}))
                log.info("coinbase ws connected, %d products", len(prods)); state["need_gapfill"] = True
                while True:
                    m = json.loads(await asyncio.wait_for(w.recv(), 60)); st["ws_msgs"] += 1; st["last_ws_msg"] = datetime.now(timezone.utc).isoformat()
                    if m.get("channel") == "candles": state["agg"].on(m)
                    if state.get("resub"): state["resub"] = False; break
        except Exception as ex:
            log.warning("coinbase ws: %r; reconnect in 10s", ex)
        await asyncio.sleep(10)

def cb_finalize(state, full=False):
    """REST-final the last closed bars for every product (also fills gaps after restarts/reconnects)."""
    cbs = closed_bar_start(); n = 0
    for i, p in enumerate(state["prods"]):
        lf = last_final(p)
        if lf is not None and lf >= cbs and not full: continue
        start = (lf - 3 * 3600) if lf else cbs - HIST_H * 3600
        try: rows = cb_rest_1h(p, start, cbs + 3600)
        except Exception as ex: log.warning("rest %s: %s", p, ex); continue
        upsert(rows, True, "rest"); n += 1
        maybe_status()
        sym = p.split("-")[0] + "USDT"
        if sym in state["bnsyms"]:
            with LOCK: r = CON.execute("SELECT MAX(t) FROM aux_bn WHERE pair=?", (p,)).fetchone()[0]
            try:
                kl = bn_klines(p, sym, (r - 3 * 3600) if r else cbs - HIST_H * 3600)
                with LOCK: CON.executemany("INSERT OR REPLACE INTO aux_bn VALUES(?,?,?,?,?,?,?,?,?,?,?)", kl); CON.commit()
            except Exception as ex: log.warning("binance %s: %s", sym, ex)
    st["aux_pairs"] = sum(1 for p in state["prods"] if p.split("-")[0] + "USDT" in state["bnsyms"])
    return n

# ---------------- Kraken ----------------
def kr_pairs():
    r = get(f"{KR}/AssetPairs")["result"]; out = {}
    for k, v in r.items():
        if v.get("quote") not in ("ZUSD", "USD") or v.get("status") != "online": continue
        ws = v.get("wsname", ""); base = ws.split("/")[0]
        b2 = {"XBT": "BTC", "XDG": "DOGE"}.get(base, base)
        if b2 in STABLE or base in STABLE: continue
        out[f"{b2}/USD"] = v["altname"]
    return out   # v2 symbol -> altname (altname = Kraken archive file name, e.g. XBTUSD)
def kr_rest_1h(pair, since=None):
    p = dict(pair=pair, interval=60)
    if since: p["since"] = since
    r = get(f"{KR}/OHLC", p); time.sleep(1.05)
    if r.get("error"): raise RuntimeError(r["error"])
    res = r["result"]; k = [x for x in res if x != "last"][0]; cb = closed_bar_start()
    return [(pair, int(x[0]), float(x[1]), float(x[2]), float(x[3]), float(x[4]), float(x[6])) for x in res[k] if int(x[0]) <= cb]
def kr_rest_1d(pair):
    r = get(f"{KR}/OHLC", dict(pair=pair, interval=1440)); time.sleep(1.05)
    res = r["result"]; k = [x for x in res if x != "last"][0]; today = int(time.time()) // 86400 * 86400
    return [(pair, int(x[0]), float(x[1]), float(x[2]), float(x[3]), float(x[4]), float(x[6])) for x in res[k] if int(x[0]) < today]

async def kr_ws_loop(state):
    while True:
        try:
            async with websockets.connect("wss://ws.kraken.com/v2", max_size=2**26, ping_interval=20) as w:
                st["ws_connects"] += 1; syms = sorted(state["pairs"])
                for i in range(0, len(syms), 50):
                    await w.send(json.dumps({"method": "subscribe", "params": {"channel": "ohlc", "symbol": syms[i:i + 50], "interval": 60, "snapshot": True}}))
                log.info("kraken ws connected, %d symbols", len(syms)); state["need_gapfill"] = True
                while True:
                    m = json.loads(await asyncio.wait_for(w.recv(), 90)); st["ws_msgs"] += 1; st["last_ws_msg"] = datetime.now(timezone.utc).isoformat()
                    if m.get("channel") == "ohlc":
                        cbs = closed_bar_start(); fin = []; prov = []
                        for d in m.get("data", []):
                            t = int(datetime.fromisoformat(d["interval_begin"][:19] + "+00:00").timestamp())
                            row = (d["symbol"], t, float(d["open"]), float(d["high"]), float(d["low"]), float(d["close"]), float(d["volume"]))
                            (fin if t <= cbs and (m.get("type") == "snapshot") else prov).append(row)
                            if m.get("type") == "update":
                                lu = state["lastupd"].get(d["symbol"])
                                if lu and lu[1] < t and lu[1] <= cbs: fin.append(lu)   # previous interval closed -> final
                                state["lastupd"][d["symbol"]] = row
                        upsert(prov, False, "ws"); upsert(fin, True, "ws")
                    if state.get("resub"): state["resub"] = False; break
        except Exception as ex:
            log.warning("kraken ws: %r; reconnect in 10s", ex)
        await asyncio.sleep(10)

def kr_sweep(state):
    """After the hour: bars still provisional (no later trade yet, or missed) -> finalize from REST; gaps after reconnect -> REST."""
    cbs = closed_bar_start(); n = 0
    with LOCK: cnt = dict(CON.execute("SELECT pair, COUNT(*) FROM candles WHERE final=1 GROUP BY pair").fetchall())
    bf = state.setdefault("backfilled", set())
    for i, p in enumerate(sorted(state["pairs"])):
        if p not in bf and cnt.get(p, 0) < 700:   # deep history (REST max 720 bars) once per pair per process
            try: upsert(kr_rest_1h(p), True, "rest"); n += 1
            except Exception as ex: log.warning("backfill %s: %s", p, ex)
            bf.add(p)
            maybe_status()
            continue
        lf = last_final(p)
        if lf is not None and lf >= cbs: continue
        if lf is not None and not state.get("need_gapfill"):
            # WS connected all hour: a provisional bar of a closed hour is complete (no more trades can land in it) -> final as-is.
            # Hours with no trades have no bar (same as Kraken's archive/REST). REST only for new pairs or after a reconnect.
            with LOCK: CON.execute("UPDATE candles SET final=1 WHERE pair=? AND final=0 AND t<=?", (p, cbs)); CON.commit()
            continue
        try: rows = kr_rest_1h(p, (lf - 3 * 3600) if lf else None)
        except Exception as ex: log.warning("rest %s: %s", p, ex); continue
        upsert(rows, True, "rest"); n += 1
        maybe_status()
    state["need_gapfill"] = False
    return n
def kr_verify(state, k=8):
    """Rotating check: compare stored final WS bars with REST for k random pairs (logged; REST wins)."""
    cbs = closed_bar_start()
    for p in random.sample(sorted(state["pairs"]), min(k, len(state["pairs"]))):
        try: rows = kr_rest_1h(p, cbs - 6 * 3600)
        except Exception: continue
        for r in rows:
            if r[1] > cbs - 3600: continue
            with LOCK: s = CON.execute("SELECT o,h,l,c,v,src FROM candles WHERE pair=? AND t=? AND final=1", (p, r[1])).fetchone()
            if s is None: continue
            st["verify_checked"] += 1
            if any(abs(a - b) > 1e-9 * max(1, abs(b)) for a, b in zip(s[:4], r[2:6])) or abs(s[4] - r[6]) > 1e-6 * max(1, r[6]):
                st["verify_mismatch"] += 1; log.info("verify mismatch %s %s stored=%s rest=%s", p, r[1], s, r[2:])
        upsert([r for r in rows if r[1] <= cbs], True, "rest")

def daily_refresh(state):
    pairs = state["prods"] if EX == "coinbase" else sorted(state["pairs"])
    for i, p in enumerate(pairs):
        try: rows = cb_rest_1d(p) if EX == "coinbase" else kr_rest_1d(p)
        except Exception as ex: log.warning("1d %s: %s", p, ex); continue
        with LOCK: CON.executemany("INSERT OR REPLACE INTO candles_1d VALUES(?,?,?,?,?,?,?)", rows); CON.commit()
        maybe_status()
    st["last_daily"] = datetime.now(timezone.utc).isoformat()

async def maint_loop(state):
    loop = asyncio.get_running_loop(); last_univ = 0; last_bar_done = None; last_day = None
    while True:
        try:
            now = time.time()
            if now - last_univ > 6 * 3600:
                if EX == "coinbase":
                    prods = await loop.run_in_executor(None, cb_products); state["bnsyms"] = await loop.run_in_executor(None, bn_symbols)
                    if set(prods) != set(state.get("prods", [])) and state.get("prods"): state["resub"] = True
                    state["prods"] = prods; st["pairs"] = len(prods); meta_set("universe", prods)
                else:
                    pm = await loop.run_in_executor(None, kr_pairs)
                    if set(pm) != set(state.get("pairs", {})) and state.get("pairs"): state["resub"] = True
                    state["pairs"] = pm; st["pairs"] = len(pm); meta_set("universe", pm)
                last_univ = now
            if EX == "coinbase" and state.get("agg"): state["agg"].flush()
            cbs = closed_bar_start(); mins = (int(now) % 3600) / 60
            if last_bar_done != cbs and mins >= 1.5:
                n = await loop.run_in_executor(None, cb_finalize if EX == "coinbase" else kr_sweep, state)
                if EX == "kraken": await loop.run_in_executor(None, kr_verify, state)
                ref = "BTC-USD" if EX == "coinbase" else "BTC/USD"
                if (last_final(ref) or 0) >= cbs:
                    st["last_final_bar"] = datetime.fromtimestamp(cbs, timezone.utc).isoformat(); open(LASTBAR, "a").close(); os.utime(LASTBAR, None)
                    meta_set("last_complete_bar", cbs)   # whole universe finalized for this bar -> bots may read it
                    last_bar_done = cbs; log.info("bar %s final (rest calls this pass: %d pairs)", st["last_final_bar"], n)
                await loop.run_in_executor(None, prune)
            day = int(now) // 86400
            if day != last_day and (int(now) % 86400) > 600:
                await loop.run_in_executor(None, daily_refresh, state); last_day = day
            write_status()
        except Exception as ex:
            log.exception("maint: %s", ex)
        await asyncio.sleep(30)

async def main():
    state = dict(prods=[], pairs={}, bnsyms=set(), agg=CBWS() if EX == "coinbase" else None, lastupd={}, need_gapfill=True)
    log.info("start PAPER ONLY public-data feed %s -> %s", EX, DB)
    if not os.path.exists(LASTBAR): open(LASTBAR, "a").close()   # stale-data clock starts at first launch
    if EX == "coinbase": state["prods"] = cb_products(); state["bnsyms"] = bn_symbols(); st["pairs"] = len(state["prods"])
    else: state["pairs"] = kr_pairs(); st["pairs"] = len(state["pairs"])
    meta_set("universe", state["prods"] if EX == "coinbase" else state["pairs"]); write_status()
    await asyncio.gather(cb_ws_loop(state) if EX == "coinbase" else kr_ws_loop(state), maint_loop(state))

if __name__ == "__main__":
    asyncio.run(main())
