"""Conservative bar-based backtester for small-account Coinbase spot trading.
Fill rules:
 - Signal computed on CLOSED bar i. Orders placed at open of bar i+1.
 - Maker limit buy at price L fills only if a later bar's LOW < L (trades THROUGH), within entry_timeout bars; fee 0.50%.
 - Taker entries fill at next open * (1+slip); fee 0.90%.
 - Take-profit = maker limit sell, fills only if HIGH > TP (strictly through); fee 0.50%.
   Not checked on the entry fill bar (conservative: unknown intrabar order).
 - Stop = taker market at stop*(1-slip) or at open if gapped below; fee 0.90%. Checked on fill bar too.
 - Same bar TP & SL -> assume SL. Time stop -> taker at close*(1-slip).
"""
import numpy as np, pandas as pd
MAKER, TAKER = 0.005, 0.009

def load(pair, g):
    df = pd.read_csv(f"./data/{pair}_{g}.csv", parse_dates=["time"])
    return df.reset_index(drop=True)

def ema(s, n): return s.ewm(span=n, adjust=False).mean()
def rsi(c, n=14):
    d = c.diff(); up = d.clip(lower=0).ewm(alpha=1/n, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100/(1+up/dn)
def atr(df, n=14):
    pc = df.close.shift(); tr = pd.concat([df.high-df.low, (df.high-pc).abs(), (df.low-pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()
def adx(df, n=14):
    up = df.high.diff(); dn = -df.low.diff()
    pdm = np.where((up>dn)&(up>0), up, 0.0); ndm = np.where((dn>up)&(dn>0), dn, 0.0)
    a = atr(df, n)
    pdi = 100*pd.Series(pdm).ewm(alpha=1/n, adjust=False).mean()/a; ndi = 100*pd.Series(ndm).ewm(alpha=1/n, adjust=False).mean()/a
    dx = 100*(pdi-ndi).abs()/(pdi+ndi)
    return dx.ewm(alpha=1/n, adjust=False).mean()

def min_tp(notional=30.0, target=0.25, fin=MAKER, fout=MAKER):
    # net = N*tp - fin*N - fout*N*(1+tp) >= target
    return (target/notional + fin + fout)/(1-fout)

def simulate(df, sig, limit_px, tp_pct, sl_pct, max_hold, entry_mode="maker", entry_timeout=4,
             slip=0.001, start_equity=30.77, i0=0, i1=None):
    """sig: bool array (signal on closed bar). limit_px: array of desired limit price (maker) at signal bar.
    tp_pct/sl_pct: scalars or arrays (fraction from fill price). Returns trades DataFrame."""
    o, h, l, c = (df[x].values for x in ("open","high","low","close"))
    n = len(df); i1 = n if i1 is None else i1
    tp_a = np.broadcast_to(tp_pct, (n,)); sl_a = np.broadcast_to(sl_pct, (n,))
    eq = start_equity; trades = []; i = max(i0, 1)
    idx = np.flatnonzero(sig[:i1]); idx = idx[idx >= i0]
    k = 0
    while k < len(idx):
        s = idx[k]
        if s < i: k += 1; continue
        if s+1 >= i1: break
        # entry
        if entry_mode == "maker":
            L = min(limit_px[s], o[s+1])  # never place a buy above market (post-only)
            fb = None
            for j in range(s+1, min(s+1+entry_timeout, i1)):
                if l[j] < L: fb = j; break
            if fb is None: i = s+1; k += 1; continue
            px, fin = L, MAKER
        else:
            fb = s+1; px = o[fb]*(1+slip); fin = TAKER
        notional = eq/(1+fin); qty = notional/px; cost = notional*(1+fin)
        tp = px*(1+tp_a[s]); sl = px*(1-sl_a[s])
        exit_px = None; reason = None; fout = None
        for j in range(fb, min(fb+max_hold+1, i1)):
            if l[j] <= sl:
                exit_px = min(o[j], sl)*(1-slip) if j > fb else sl*(1-slip); reason="SL"; fout=TAKER; break
            if j > fb and h[j] > tp:
                exit_px = tp; reason="TP"; fout=MAKER; break
        if exit_px is None:
            j = min(fb+max_hold, i1-1); exit_px = c[j]*(1-slip); reason="TIME"; fout=TAKER
        proceeds = qty*exit_px*(1-fout); pnl = proceeds-cost; eq += pnl
        trades.append((df.time.iloc[s], df.time.iloc[fb], df.time.iloc[j], px, exit_px, reason, pnl, eq))
        i = j+1; k += 1
    return pd.DataFrame(trades, columns=["signal","entry_t","exit_t","entry","exit","reason","pnl","equity"])

def stats(t, start=30.77):
    if len(t)==0: return dict(trades=0, win=np.nan, avg=np.nan, total=0.0, mdd=0.0, lstreak=0, tp_rate=np.nan)
    eq = np.concatenate([[start], t.equity.values]); peak = np.maximum.accumulate(eq); mdd = ((peak-eq)).max()
    w = (t.pnl>0).values; ls=cur=0
    for x in w: cur = 0 if x else cur+1; ls=max(ls,cur)
    return dict(trades=len(t), win=round(w.mean()*100,1), avg=round(t.pnl.mean(),3), total=round(t.pnl.sum(),2),
                mdd=round(mdd,2), lstreak=ls, tp_rate=round((t.reason=="TP").mean()*100,1))
