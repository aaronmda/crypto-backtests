#!/usr/bin/env python3
"""PAPER ONLY premove-GROWTH variant (2026-11-30): same frozen model/rules as paper-premove but threshold 0.9183959 (Y2 93rd pct),
8 slots, COMPOUNDING stake = 15% of equity-at-cost per fill (cash-limited, <= 5% of fill-bar $vol). BACKTEST (compound.py, fees incl.,
no leverage): Y2 $200 -> $1,626.53 (MTM DD 23.2%); held-out Y3 $200 -> $865.96 (MTM DD 35.5%, 1,145 trades, 85.8% win).
--- original docstring follows ---
PAPER ONLY - 'pre-move dip' bot (BD-4, 2026-11-28). Public unauthenticated GETs only (Coinbase Exchange candles/products,
Binance public klines). No account, no API keys, no orders. Simulated fills only.
Rule = BACKTEST b1 rule (diag2.py/audit.py, frozen LightGBM trained on data < 2024-11-23, threshold = Y2 95th pct of scores = 0.931866):
  After each closed 1h bar t, for every online Coinbase USD pair whose trailing-7d avg $volume >= $250k/day: score 57 closed-bar
  features (feat.py; incl. market-wide breadth/BTC context and Binance taker flow). If score >= threshold: simulated post-only
  limit buy at L = min(close*(1-4%), next open), valid 3 bars, fills only if a later low trades THROUGH L (maker 0.5%).
  Exit: maker TP at L*1.05 (strictly through, never on the fill bar) or time stop at the close of fill_bar+48 (taker 0.9% + slip).
  No price stop. $200 paper, 3 slots, fixed stake $66.67, one position per pair; a pair is blocked until its (even skipped) trade exits.
Held-out BACKTEST (2025-11-25..2026-11-28, 447 pairs incl. delisted, fixed stake, 3 slots): 512 trades, 86.3% win, +$331.48, DD 34.4%."""
import json, os, sys, time, math, logging, pickle, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone, timedelta
for k in os.environ:
    if "API_KEY" in k.upper() or "API_SECRET" in k.upper(): sys.exit(f"REFUSING: credential-like env var set: {k}")
import numpy as np, pandas as pd, lightgbm as lgb
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
from feat import feats
CFG = json.load(open(os.path.join(H, "config.json")))
assert CFG.get("dry_run") is True and not CFG.get("exchange", {}).get("key"), "paper only"
CB = "https://api.exchange.coinbase.com"; BN = "https://data-api.binance.vision/api/v3"
STATE = os.path.join(H, "state.json"); TRADES = os.path.join(H, "trades.jsonl"); CACHE = os.path.join(H, "cache.pkl")
os.makedirs(os.path.join(H, "logs"), exist_ok=True)
logging.basicConfig(filename=os.path.join(H, "logs", "premove.log"), level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger()
STABLE = {'USDT','USDC','DAI','PYUSD','EURC','GUSD','PAX','USDS','FDUSD','TUSD','RLUSD','EURQ','USD1','PAXG','XAUT','WBTC','CBBTC','CBETH','LSETH',
          'MSOL','JITOSOL','WETH','STETH','BUSD','UST','MUSD','RAI','USDP','EURT','GYEN','CGLD','WAXL','MOG'}
LISTING = json.load(open(os.path.join(H, "listing.json"))); SPREADS = json.load(open(os.path.join(H, "spreads.json")))
BOOST = lgb.Booster(model_file=os.path.join(H, CFG["model_file"])); FE = BOOST.feature_name()
HR = pd.Timedelta("1h")

def get(url, params=None, tries=6):
    u = url + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(u, headers={"User-Agent": "paper-premove-growth/1.0"})  # GET only, no auth header
    for a in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=20) as r: return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or a == tries - 1: raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if a == tries - 1: raise
        time.sleep(2 * 2 ** a)

def products():
    return sorted(p["id"] for p in get(CB + "/products") if p["quote_currency"] == "USD" and p["status"] == "online"
                  and not p.get("trading_disabled") and p["base_currency"] not in STABLE)

def cb_candles(pair, start, end):
    rows = []; t = start
    while t < end:
        e = min(t + timedelta(hours=300), end)
        rows += get(f"{CB}/products/{pair}/candles", dict(granularity=3600, start=t.isoformat(), end=e.isoformat())); t = e; time.sleep(0.15)
    if not rows: return None
    df = pd.DataFrame(rows, columns=["time", "low", "high", "open", "close", "volume"]).drop_duplicates("time")
    df["time"] = pd.to_datetime(df.time, unit="s", utc=True); return df.set_index("time").sort_index()

def bn_klines(sym, start_ms):
    rows = []; t = start_ms
    while True:
        k = get(f"{BN}/klines", dict(symbol=sym, interval="1h", startTime=t, limit=1000))
        if not k: break
        rows += k; t = k[-1][0] + 3600000
        if len(k) < 1000: break
        time.sleep(0.1)
    if not rows: return None
    df = pd.DataFrame(rows).iloc[:, [0, 1, 2, 3, 4, 5, 7, 8, 9, 10]]; df.columns = ['t','o','h','l','c','v','qv','n','tbv','tbqv']
    df = df.astype(float); df.index = pd.to_datetime(df.t.astype("int64"), unit="ms", utc=True); return df.drop(columns="t")

def listing_date(pair):
    if pair not in LISTING:
        try:
            end = datetime.now(timezone.utc); rows = []
            for s in (end - timedelta(days=600), end - timedelta(days=300)):
                rows += get(f"{CB}/products/{pair}/candles", dict(granularity=86400, start=s.isoformat(), end=(s + timedelta(days=300)).isoformat()))
            first = pd.to_datetime(min(r[0] for r in rows), unit="s", utc=True) if rows else pd.Timestamp.now(tz="UTC")
            LISTING[pair] = str(first if first > pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=590) else pd.Timestamp("2020-01-01", tz="UTC"))
        except Exception as ex:
            log.warning("listing date %s: %s", pair, ex); LISTING[pair] = str(pd.Timestamp("2020-01-01", tz="UTC"))
    return pd.Timestamp(LISTING[pair])

def prep(df, upto):
    """Same as research feat.load(): hourly reindex, volume 0 and OHLC = prior close on no-trade hours; extended to `upto`."""
    idx = pd.date_range(df.index[0], upto, freq="1h"); d = df.reindex(idx); d["volume"] = d.volume.fillna(0); c = d.close.ffill()
    for k in ("open", "high", "low"): d[k] = d[k].fillna(c)
    d["close"] = c; return d

def build_features(raw, bnd, t):
    """raw: pair -> candles (closed bars <= t). Returns per-pair feature frames (same code path as research build2.py)."""
    raw = {p: prep(d, t) for p, d in raw.items() if d is not None and len(d) and d.index[-1] >= t - pd.Timedelta("48h")}
    raw = {p: d for p, d in raw.items() if len(d) > 24 * 30}
    btc = raw["BTC-USD"].close
    C = pd.DataFrame({p: d.close for p, d in raw.items()}); V = pd.DataFrame({p: d.volume * d.close for p, d in raw.items()})
    live = V.rolling(168, min_periods=24).mean() * 24 >= 2.5e5
    R1 = C.pct_change(fill_method=None).where(live); R4 = C.pct_change(4, fill_method=None).where(live); R24 = C.pct_change(24, fill_method=None).where(live)
    VS = (V / (V.rolling(168, min_periods=48).median() + 1e-9)).where(live); nl = live.sum(axis=1).clip(lower=1)
    mkt = pd.DataFrame(dict(m_r1=R1.median(axis=1), m_r4=R4.median(axis=1), m_r24=R24.median(axis=1), m_br4=(R4 > 0).sum(axis=1) / nl,
                            m_vspk=(VS > 3).sum(axis=1) / nl, m_pump=(R4 > 0.08).sum(axis=1) / nl))
    rank4 = R4.rank(axis=1, pct=True); rank24 = R24.rank(axis=1, pct=True); out = {}
    for p, d in raw.items():
        F = feats(d, btc, mkt, bnd.get(p)); F["xr4"] = rank4[p]; F["xr24"] = rank24[p]
        F["age_c"] = np.minimum(((d.index - listing_date(p)).total_seconds() / 3600).values, 24 * 365)
        for c in FE:
            if c not in F.columns: F[c] = np.nan   # no Binance market -> NaN (as in training)
        out[p] = (d, F)
    return out

def slip(p): return min(max(SPREADS.get(p, {}).get("slip", CFG["default_slip"]), 0.0005), 0.02)

def load_state():
    if os.path.exists(STATE): return json.load(open(STATE))
    return dict(cash=CFG["wallet"], realized=0.0, positions=[], pendings=[], blocked_until={}, last_t=None, started=datetime.now(timezone.utc).isoformat(),
                n_trades=0, n_wins=0, n_skipped_slots=0)

def save_state(S):
    tmp = STATE + ".tmp"; json.dump(S, open(tmp, "w"), indent=1, default=str); os.replace(tmp, STATE)

def step_bar(S, frames, t):
    """Process closed bar t for all pairs: exits -> fills -> new signals (same order/semantics as research outcome()+portfolio)."""
    ts = str(t); mk, tk = CFG["maker_fee"], CFG["taker_fee"]
    keep = []
    for pos in S["positions"]:                       # 1) exits
        d = frames.get(pos["pair"], (None,))[0]
        if d is None or t not in d.index: keep.append(pos); continue
        b = d.loc[t]; nb = pos["bars"] + 1; fb_bar = (pd.Timestamp(pos["fill_t"]) == t)
        ex = None
        if not fb_bar and b.high > pos["tp_px"]: ex, fo, why = pos["tp_px"], mk, "TP"
        elif nb >= CFG["max_hold_bars"]: ex, fo, why = b.close * (1 - slip(pos["pair"])), tk, "TIME"
        if ex is None: pos["bars"] = nb; keep.append(pos); continue
        r = (ex / pos["px"]) * (1 - fo) / (1 + mk) - 1; pnl = pos["stake"] * r
        S["blocked_until"][pos["pair"]] = ts
        if pos["stake"] > 0:
            S["cash"] += pos["stake"] + pnl; S["realized"] += pnl; S["n_trades"] += 1; S["n_wins"] += int(pnl > 0)
            rec = dict(pair=pos["pair"], signal_t=pos["signal_t"], fill_t=pos["fill_t"], exit_t=ts, entry=pos["px"], exit=ex, why=why, ret=r, stake=pos["stake"], pnl=pnl, score=pos["score"])
            open(TRADES, "a").write(json.dumps(rec) + "\n"); log.info("EXIT %s %s ret=%.4f pnl=$%.2f", pos["pair"], why, r, pnl)
    S["positions"] = keep
    # 2) fills (oldest signal first; first fill per pair wins, other pendings of that pair cancelled)
    pend = sorted(S["pendings"], key=lambda x: x["signal_t"]); newp = []; filled = set()
    for o in pend:
        p = o["pair"]; d = frames.get(p, (None,))[0]
        if p in filled: continue
        if d is None or t not in d.index: newp.append(o); continue
        b = d.loc[t]
        if o["L"] is None: o["L"] = min(o["limit0"], float(b.open))   # L = min(close*(1-dip), next open)
        if b.low < o["L"]:
            filled.add(p); real = sum(1 for x in S["positions"] if x["stake"] > 0)
            if real >= CFG["slots"]: stake = 0.0
            elif CFG.get("stake_mode") == "frac_equity":   # GROWTH: compounding, stake = frac x (cash + open stakes at cost), cash-limited, <= fill-bar $vol / liq_div
                eqc = S["cash"] + sum(x["stake"] for x in S["positions"] if x["stake"] > 0)
                stake = min(CFG["stake_frac"] * eqc, S["cash"], float(b.volume) * float(b.close) / CFG.get("liq_div", 20.0))
            else: stake = min(CFG["stake_fixed"], S["cash"])
            if stake < 1.0: stake = 0.0; S["n_skipped_slots"] += 1
            S["cash"] -= stake
            S["positions"].append(dict(pair=p, signal_t=o["signal_t"], fill_t=ts, px=o["L"], tp_px=o["L"] * (1 + CFG["tp"]), bars=0, stake=stake, score=o["score"]))
            log.info("FILL %s px=%.8g stake=$%.2f score=%.4f%s", p, o["L"], stake, o["score"], "" if stake else " (slots full -> shadow)")
            continue
        o["waited"] += 1
        if o["waited"] < CFG["fill_wait_bars"]: newp.append(o)
    S["pendings"] = [o for o in newp if o["pair"] not in filled]
    # 3) signals on bar t
    rows = []; pairs = []
    for p, (d, F) in frames.items():
        if t not in F.index: continue
        if any(x["pair"] == p for x in S["positions"]): continue
        bu = S["blocked_until"].get(p)
        if bu is not None and pd.Timestamp(bu) >= t: continue
        f = F.loc[t]
        if not (f.dvlog >= math.log10(CFG["liq_min_usd_day"] / 24)) or len(d.loc[:t]) < CFG["min_hist_bars"]: continue
        rows.append(f[FE].values.astype(float)); pairs.append(p)
    n_sig = 0
    if rows:
        sc = BOOST.predict(np.vstack(rows))
        for p, s in zip(pairs, sc):
            if s >= CFG["threshold"]:
                c = float(frames[p][0].loc[t].close); n_sig += 1
                S["pendings"].append(dict(pair=p, signal_t=ts, limit0=c * (1 - CFG["dip"]), L=None, waited=0, score=float(s)))
                log.info("SIGNAL %s score=%.4f close=%.8g bid=%.8g", p, s, c, c * (1 - CFG["dip"]))
        log.info("bar %s scored=%d max=%.4f signals=%d", ts, len(pairs), float(np.max(sc)), n_sig)
    S["last_t"] = ts

def equity(S, frames):
    m = 0.0
    for x in S["positions"]:
        if x["stake"] > 0:
            d = frames.get(x["pair"], (None,))[0]; c = float(d.close.iloc[-1]) if d is not None else x["px"]; m += x["stake"] * c / x["px"]
    return S["cash"] + m

def main():
    S = load_state(); data = pickle.load(open(CACHE, "rb")) if os.path.exists(CACHE) else dict(cb={}, bn={}, prods=[], prods_t=None, bnsyms=[], bnsyms_t=None)
    log.info("start PAPER ONLY premove-GROWTH bot (frac_equity stake); state cash=%.2f positions=%d", S["cash"], len(S["positions"]))
    save_state(S)   # touch state.json at once so the healthcheck sees a live bot during the ~10-15 min first backfill
    while True:
        try:
            now = datetime.now(timezone.utc); t = pd.Timestamp(now).floor("h") - HR   # last CLOSED bar start
            if S["last_t"] is not None and pd.Timestamp(S["last_t"]) >= t:
                time.sleep(max(30, (pd.Timestamp(now).floor("h") + pd.Timedelta("1h2min") - pd.Timestamp(now)).total_seconds())); continue
            if not data["prods_t"] or now - data["prods_t"] > timedelta(hours=6): data["prods"] = products(); data["prods_t"] = now
            if not data["bnsyms_t"] or now - data["bnsyms_t"] > timedelta(hours=24):
                info = get(f"{BN}/exchangeInfo", dict(permissions="SPOT")); data["bnsyms"] = sorted(x["symbol"] for x in info["symbols"] if x["status"] == "TRADING" and x["quoteAsset"] == "USDT"); data["bnsyms_t"] = now
            end = now.replace(minute=0, second=0, microsecond=0); nb = CFG["history_bars"]
            for ip, p in enumerate(data["prods"]):
                if ip % 25 == 0: os.utime(STATE, None)   # liveness for healthcheck during long fetch loops
                old = data["cb"].get(p); st = (old.index[-1].to_pydatetime() - timedelta(hours=3)) if old is not None and len(old) else end - timedelta(hours=nb)
                try: new = cb_candles(p, st, end)
                except Exception as ex: log.warning("candles %s: %s", p, ex); continue
                if new is not None: new = new[new.index <= t]
                if old is not None and new is not None: new = pd.concat([old, new]); new = new[~new.index.duplicated(keep="last")].sort_index()
                elif new is None: new = old
                if new is not None: data["cb"][p] = new.iloc[-nb - 50:]
                sym = p.split("-")[0] + "USDT"
                if sym in data["bnsyms"]:
                    ob = data["bn"].get(p); sm = int(((ob.index[-1] - pd.Timedelta("3h")) if ob is not None and len(ob) else pd.Timestamp(end) - pd.Timedelta(hours=nb)).timestamp() * 1000)
                    try: nbk = bn_klines(sym, sm)
                    except Exception as ex: log.warning("binance %s: %s", sym, ex); nbk = None
                    if nbk is not None:
                        nbk = nbk[nbk.index <= t]
                        if ob is not None: nbk = pd.concat([ob, nbk]); nbk = nbk[~nbk.index.duplicated(keep="last")].sort_index()
                        data["bn"][p] = nbk.iloc[-nb - 50:]
            data["cb"] = {p: d for p, d in data["cb"].items() if p in data["prods"]}
            pickle.dump(data, open(CACHE + ".tmp", "wb")); os.replace(CACHE + ".tmp", CACHE)
            frames = build_features(data["cb"], data["bn"], t)
            if S["last_t"] is None: S["last_t"] = str(t - HR); log.info("first run: trading starts with bar %s (no history replay)", t)
            bars = pd.date_range(pd.Timestamp(S["last_t"]) + HR, t, freq="1h")
            for bt in bars[-6:]: step_bar(S, frames, bt)   # catch up at most 6 missed bars
            S["last_t"] = str(t); S["equity_mark"] = equity(S, frames); S["heartbeat"] = datetime.now(timezone.utc).isoformat(); save_state(S)
            log.info("heartbeat t=%s pairs=%d cash=%.2f equity=%.2f open=%d pending=%d closed=%d wins=%d realized=%.2f",
                     t, len(frames), S["cash"], S["equity_mark"], sum(1 for x in S["positions"] if x["stake"] > 0), len(S["pendings"]), S["n_trades"], S["n_wins"], S["realized"])
        except Exception as ex:
            log.exception("loop error: %s", ex); time.sleep(120)

def status():
    S = load_state(); print(f"cash=${S['cash']:.2f} equity_mark=${S.get('equity_mark', S['cash']):.2f} realized=${S['realized']:.2f} closed={S['n_trades']} wins={S['n_wins']} skipped_slots={S['n_skipped_slots']} last_bar={S['last_t']} heartbeat={S.get('heartbeat')}")
    for x in S["positions"]: print(f"  OPEN {x['pair']} fill={x['fill_t']} px={x['px']:.8g} tp={x['tp_px']:.8g} bars={x['bars']} stake=${x['stake']:.2f}{' (shadow)' if not x['stake'] else ''}")
    for o in S["pendings"]: print(f"  BID  {o['pair']} signal={o['signal_t']} limit~{o['limit0']:.8g} score={o['score']:.4f}")

if __name__ == "__main__":
    status() if len(sys.argv) > 1 and sys.argv[1] == "status" else main()
