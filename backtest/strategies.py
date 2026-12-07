import numpy as np, pandas as pd, itertools
from engine import *

def features(df):
    f = {}
    c = df.close
    f["ema20"], f["ema50"], f["ema200"] = ema(c,20), ema(c,50), ema(c,200)
    f["rsi"] = rsi(c,14)
    m = c.rolling(20).mean(); sd = c.rolling(20).std()
    f["bbm"], f["bbsd"] = m, sd
    f["atr"] = atr(df,14)
    f["adx"] = adx(df,14)
    f["hh20"] = df.high.rolling(20).max().shift(1); f["hh50"] = df.high.rolling(50).max().shift(1)
    f["ll48"] = df.low.rolling(48).min(); f["hh48"] = df.high.rolling(48).max()
    f["vsma"] = df.volume.rolling(20).mean()
    return {k: v.values for k, v in f.items()}

TPS=[0.019,0.025,0.035]; SLS=[0.02,0.03,0.05]; HOLDS=[24,72]
def grid(name):
    ex = list(itertools.product(TPS,SLS,HOLDS))
    if name=="mr_bb":  return [dict(r=r,k=k,trend=t,d=d,tp=a,sl=b,hold=hh) for r,k,t,d in itertools.product([25,30,35],[2.0,2.5],[True,False],[0.0,0.003]) for a,b,hh in ex]
    if name=="ema_pb": return [dict(rmin=r,tp=a,sl=b,hold=hh) for r in [40,50] for a,b,hh in ex]
    if name=="breakout": return [dict(n=n,vm=vm,mode=mo,tp=a,sl=b,hold=hh) for n,vm,mo in itertools.product([20,50],[1.5,2.5],["taker","maker"]) for a,b,hh in ex]
    if name=="range":  return [dict(ax=ax,pos=p,tp=a,sl=b,hold=hh) for ax,p in itertools.product([20,25],[0.15,0.3]) for a,b,hh in ex]
    if name=="random": return [dict(p=0.02,tp=a,sl=b,hold=hh) for a,b,hh in ex]

def signals(name, df, f, p):
    c = df.close.values; ok = ~np.isnan(f["ema200"]); mode="maker"
    if name=="mr_bb":
        sig = (c < f["bbm"]-p["k"]*f["bbsd"]) & (f["rsi"] < p["r"])
        if p["trend"]: sig &= c > f["ema200"]
        lim = c*(1-p["d"])
    elif name=="ema_pb":
        sig = (f["ema20"]>f["ema50"]) & (f["ema50"]>f["ema200"]) & (c>f["ema20"]) & (f["rsi"]>p["rmin"])
        lim = f["ema20"]
    elif name=="breakout":
        hh = f["hh20"] if p["n"]==20 else f["hh50"]
        sig = (c>hh) & (df.volume.values > p["vm"]*f["vsma"]) & (c>f["ema200"])
        lim = hh; mode = p["mode"]
    elif name=="range":
        rng = f["hh48"]-f["ll48"]; pos = (c-f["ll48"])/np.where(rng>0,rng,np.nan)
        sig = (f["adx"]<p["ax"]) & (pos<p["pos"]) & (rng/c > 0.04)
        lim = c*(1-0.002)
    elif name=="random":
        rs = np.random.default_rng(7); sig = rs.random(len(c)) < p["p"]; lim = c
    sig = np.nan_to_num(sig, nan=0).astype(bool) & ok
    return sig, lim, mode
