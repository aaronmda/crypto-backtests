#!/usr/bin/env python3
"""PAPER ONLY dip bot reading the SHARED local market-data store (feeds/feedstore.py; written by paper-feed-<exchange>).
No network calls at all, no account, no API keys, no orders. Simulated fills only.
Same bar semantics as premove_paper.py / research outcome(): after each closed 1h bar t, score liquid pairs with a FROZEN LightGBM model;
score >= threshold -> simulated post-only bid L = min(close*(1-dip), next open), valid fill_wait_bars, fills only if a later low trades
THROUGH L (maker). Exit: maker TP at L*(1+tp) (strictly through, never on the fill bar) or time stop at close of fill_bar+max_hold (taker+slip).
Optional portfolio stop (pstop_dd, pstop_pause_h): if marked equity < peak*(1-pstop_dd) -> close all funded positions at the bar close
(taker+slip), they keep blocking their pair as shadows until their natural exit, no new funded fills for pstop_pause_h hours, peak reset."""
import json, os, sys, time, math, logging
from datetime import datetime, timezone
for k in os.environ:
    if "API_KEY" in k.upper() or "API_SECRET" in k.upper(): sys.exit(f"REFUSING: credential-like env var set: {k}")
import numpy as np, pandas as pd, lightgbm as lgb
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); sys.path.insert(0, os.path.join(os.path.dirname(H), "feeds"))
from feat import feats
import feedstore
CFG = json.load(open(os.path.join(H, "config.json")))
assert CFG.get("dry_run") is True and not CFG.get("exchange", {}).get("key"), "paper only"
EX = CFG["feed"]; NAME = CFG["name"]
STATE = os.path.join(H, "state.json"); TRADES = os.path.join(H, "trades.jsonl")
os.makedirs(os.path.join(H, "logs"), exist_ok=True)
logging.basicConfig(filename=os.path.join(H, "logs", f"{NAME}.log"), level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger()
STABLE = set(CFG.get("exclude_bases", []))
LISTING = json.load(open(os.path.join(H, CFG["listing_file"]))) if CFG.get("listing_file") else {}
SPREADS = json.load(open(os.path.join(H, CFG["spreads_file"]))) if CFG.get("spreads_file") else {}
ALIAS = CFG.get("alias", {})   # store symbol -> research name (Kraken: BTC/USD -> XBTUSD)
BOOST = lgb.Booster(model_file=os.path.join(H, CFG["model_file"])); FE = BOOST.feature_name()
HR = pd.Timedelta("1h")

def rname(p):
    if EX == "kraken":
        uni = UNI.get("map", {}); return uni.get(p) or p.replace("/", "")
    return p
UNI = {}
def base_of(p): return p.split("/")[0] if EX == "kraken" else p.split("-")[0]
def listing_date(p, d):
    v = LISTING.get(rname(p))
    if v: return pd.Timestamp(v)
    return d.index[0] if len(d) < 2500 else pd.Timestamp("2020-01-01", tz="UTC")   # first stored bar if young
def prep(df, upto):
    idx = pd.date_range(df.index[0], upto, freq="1h"); d = df.reindex(idx); d["volume"] = d.volume.fillna(0); c = d.close.ffill()
    for k in ("open", "high", "low"): d[k] = d[k].fillna(c)
    d["close"] = c; return d
def build_features(raw, bnd, t):
    raw = {p: prep(d, t) for p, d in raw.items() if d is not None and len(d) and d.index[-1] >= t - pd.Timedelta("48h")}
    raw = {p: d for p, d in raw.items() if len(d) > 24 * 30}
    if CFG.get("min_ret_std"): raw = {p: d for p, d in raw.items() if d.close.pct_change().std() >= CFG["min_ret_std"]}
    btc = raw[CFG["btc_symbol"]].close
    C = pd.DataFrame({p: d.close for p, d in raw.items()}); V = pd.DataFrame({p: d.volume * d.close for p, d in raw.items()})
    live = V.rolling(168, min_periods=24).mean() * 24 >= 2.5e5
    R1 = C.pct_change(fill_method=None).where(live); R4 = C.pct_change(4, fill_method=None).where(live); R24 = C.pct_change(24, fill_method=None).where(live)
    VS = (V / (V.rolling(168, min_periods=48).median() + 1e-9)).where(live); nl = live.sum(axis=1).clip(lower=1)
    mkt = pd.DataFrame(dict(m_r1=R1.median(axis=1), m_r4=R4.median(axis=1), m_r24=R24.median(axis=1), m_br4=(R4 > 0).sum(axis=1) / nl,
                            m_vspk=(VS > 3).sum(axis=1) / nl, m_pump=(R4 > 0.08).sum(axis=1) / nl))
    rank4 = R4.rank(axis=1, pct=True); rank24 = R24.rank(axis=1, pct=True); out = {}
    for p, d in raw.items():
        F = feats(d, btc, mkt, bnd.get(p)); F["xr4"] = rank4[p]; F["xr24"] = rank24[p]
        F["age_c"] = np.minimum(((d.index - listing_date(p, d)).total_seconds() / 3600).values, 24 * 365)
        for c in FE:
            if c not in F.columns: F[c] = np.nan
        out[p] = (d, F)
    return out
def slip(p): return min(max(SPREADS.get(rname(p), {}).get("slip", CFG["default_slip"]), 0.0005), 0.02)
def load_state():
    if os.path.exists(STATE): return json.load(open(STATE))
    return dict(cash=CFG["wallet"], realized=0.0, positions=[], pendings=[], blocked_until={}, last_t=None, started=datetime.now(timezone.utc).isoformat(),
                n_trades=0, n_wins=0, n_skipped_slots=0, peak=CFG["wallet"], pause_until=None, n_pstops=0)
def save_state(S):
    tmp = STATE + ".tmp"; json.dump(S, open(tmp, "w"), indent=1, default=str); os.replace(tmp, STATE)
def close_pos(S, pos, ex, fo, why, ts):
    mk = CFG["maker_fee"]; r = (ex / pos["px"]) * (1 - fo) / (1 + mk) - 1; pnl = pos["stake"] * r
    S["cash"] += pos["stake"] + pnl; S["realized"] += pnl; S["n_trades"] += 1; S["n_wins"] += int(pnl > 0)
    rec = dict(pair=pos["pair"], signal_t=pos["signal_t"], fill_t=pos["fill_t"], exit_t=ts, entry=pos["px"], exit=ex, why=why, ret=r, stake=pos["stake"], pnl=pnl, score=pos["score"])
    open(TRADES, "a").write(json.dumps(rec) + "\n"); log.info("EXIT %s %s ret=%.4f pnl=$%.2f", pos["pair"], why, r, pnl)
def step_bar(S, frames, t):
    ts = str(t); mk, tk = CFG["maker_fee"], CFG["taker_fee"]; keep = []
    for pos in S["positions"]:
        d = frames.get(pos["pair"], (None,))[0]
        if d is None or t not in d.index: keep.append(pos); continue
        b = d.loc[t]; nb = pos["bars"] + 1; fb_bar = (pd.Timestamp(pos["fill_t"]) == t); ex = None
        if not fb_bar and b.high > pos["tp_px"]: ex, fo, why = pos["tp_px"], mk, "TP"
        elif nb >= CFG["max_hold_bars"]: ex, fo, why = b.close * (1 - slip(pos["pair"])), tk, "TIME"
        if ex is None: pos["bars"] = nb; keep.append(pos); continue
        S["blocked_until"][pos["pair"]] = ts
        if pos["stake"] > 0: close_pos(S, pos, ex, fo, why, ts)
    S["positions"] = keep
    paused = S.get("pause_until") and pd.Timestamp(S["pause_until"]) > t
    pend = sorted(S["pendings"], key=lambda x: x["signal_t"]); newp = []; filled = set()
    for o in pend:
        p = o["pair"]; d = frames.get(p, (None,))[0]
        if p in filled: continue
        if d is None or t not in d.index: newp.append(o); continue
        b = d.loc[t]
        if o["L"] is None: o["L"] = min(o["limit0"], float(b.open))
        if b.low < o["L"]:
            filled.add(p); real = sum(1 for x in S["positions"] if x["stake"] > 0)
            if real >= CFG["slots"] or paused: stake = 0.0
            elif CFG.get("stake_mode") == "frac_equity":
                eqc = S["cash"] + sum(x["stake"] for x in S["positions"] if x["stake"] > 0)
                stake = min(CFG["stake_frac"] * eqc, S["cash"], float(b.volume) * float(b.close) / CFG.get("liq_div", 20.0))
            else: stake = min(CFG["stake_fixed"], S["cash"])
            if stake < 1.0: stake = 0.0; S["n_skipped_slots"] += 1
            S["cash"] -= stake
            S["positions"].append(dict(pair=p, signal_t=o["signal_t"], fill_t=ts, px=o["L"], tp_px=o["L"] * (1 + CFG["tp"]), bars=0, stake=stake, score=o["score"]))
            log.info("FILL %s px=%.8g stake=$%.2f score=%.4f%s", p, o["L"], stake, o["score"], "" if stake else (" (paused by portfolio stop -> shadow)" if paused else " (slots full -> shadow)"))
            continue
        o["waited"] += 1
        if o["waited"] < CFG["fill_wait_bars"]: newp.append(o)
    S["pendings"] = [o for o in newp if o["pair"] not in filled]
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
    # portfolio stop (marked at this bar's close)
    eq = equity(S, frames, t)
    if CFG.get("pstop_dd"):
        if eq < S["peak"] * (1 - CFG["pstop_dd"]) and any(x["stake"] > 0 for x in S["positions"]):
            for pos in S["positions"]:
                if pos["stake"] > 0:
                    d = frames.get(pos["pair"], (None,))[0]; c = float(d.loc[:t].close.iloc[-1]) if d is not None else pos["px"]
                    close_pos(S, pos, c * (1 - slip(pos["pair"])), tk, "PSTOP", ts); pos["stake"] = 0.0
            S["pause_until"] = str(t + pd.Timedelta(hours=CFG["pstop_pause_h"])); S["n_pstops"] = S.get("n_pstops", 0) + 1; S["peak"] = S["cash"]
            log.info("PSTOP equity %.2f < peak*(1-%.2f); all funded positions closed; paused until %s", eq, CFG["pstop_dd"], S["pause_until"])
        else: S["peak"] = max(S.get("peak", CFG["wallet"]), eq)
    S["last_t"] = ts
def equity(S, frames, t=None):
    m = 0.0
    for x in S["positions"]:
        if x["stake"] > 0:
            d = frames.get(x["pair"], (None,))[0]
            c = (float(d.loc[:t].close.iloc[-1]) if t is not None else float(d.close.iloc[-1])) if d is not None else x["px"]; m += x["stake"] * c / x["px"]
    return S["cash"] + m
def main():
    S = load_state(); log.info("start PAPER ONLY %s (shared %s feed store); cash=%.2f positions=%d", NAME, EX, S["cash"], len(S["positions"])); save_state(S)
    while True:
        try:
            now = datetime.now(timezone.utc); t = pd.Timestamp(now).floor("h") - HR
            lfb = feedstore.last_final_bar(EX)
            if lfb is None or lfb < t or (S["last_t"] is not None and pd.Timestamp(S["last_t"]) >= t):
                os.utime(STATE, None) if os.path.exists(STATE) else None
                time.sleep(30); continue
            time.sleep(CFG.get("start_delay_s", 0))   # stagger the bots reading the store
            uni = feedstore.universe(EX)
            if EX == "kraken": UNI["map"] = uni; syms = sorted(uni)
            else: syms = list(uni)
            syms = [p for p in syms if base_of(p) not in STABLE and not (CFG.get("exclude_suffix_x") and base_of(p).endswith("x"))]
            raw = feedstore.hourly(EX, syms, bars=CFG["history_bars"], upto=t)
            bnd = feedstore.binance_aux(syms, bars=CFG["history_bars"]) if CFG.get("use_binance") else {}
            bnd = {p: d[d.index <= t] for p, d in bnd.items()}
            frames = build_features(raw, bnd, t)
            if S["last_t"] is None: S["last_t"] = str(t - HR); log.info("first run: trading starts with bar %s (no history replay)", t)
            bars = pd.date_range(pd.Timestamp(S["last_t"]) + HR, t, freq="1h")
            for bt in bars[-6:]: step_bar(S, frames, bt)
            S["last_t"] = str(t); S["equity_mark"] = equity(S, frames); S["heartbeat"] = datetime.now(timezone.utc).isoformat(); save_state(S)
            log.info("heartbeat t=%s pairs=%d cash=%.2f equity=%.2f open=%d pending=%d closed=%d wins=%d realized=%.2f",
                     t, len(frames), S["cash"], S["equity_mark"], sum(1 for x in S["positions"] if x["stake"] > 0), len(S["pendings"]), S["n_trades"], S["n_wins"], S["realized"])
        except Exception as ex:
            log.exception("loop error: %s", ex); time.sleep(120)
def status():
    S = load_state(); print(f"cash=${S['cash']:.2f} equity_mark=${S.get('equity_mark', S['cash']):.2f} realized=${S['realized']:.2f} closed={S['n_trades']} wins={S['n_wins']} skipped={S['n_skipped_slots']} pstops={S.get('n_pstops',0)} last_bar={S['last_t']} heartbeat={S.get('heartbeat')}")
    for x in S["positions"]: print(f"  OPEN {x['pair']} fill={x['fill_t']} px={x['px']:.8g} tp={x['tp_px']:.8g} bars={x['bars']} stake=${x['stake']:.2f}{' (shadow)' if not x['stake'] else ''}")
    for o in S["pendings"]: print(f"  BID  {o['pair']} signal={o['signal_t']} limit~{o['limit0']:.8g} score={o['score']:.4f}")
if __name__ == "__main__":
    status() if len(sys.argv) > 1 and sys.argv[1] == "status" else main()
