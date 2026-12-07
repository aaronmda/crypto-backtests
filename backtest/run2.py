"""Round 2: BTC regime filter, capitulation dips, and 6h timeframe over ~3y with wider exits."""
import sys, numpy as np, pandas as pd, itertools, json
from multiprocessing import Pool
sys.path.insert(0,"./backtest")
from engine import *; from strategies import features
PAIRS=["DOGE-USD","XLM-USD","BTC-USD","ETH-USD","SOL-USD","XRP-USD","AVAX-USD","LINK-USD","SUI-USD","ADA-USD"]
def exits(g):
    if g==21600: return list(itertools.product([0.025,0.04,0.06,0.10],[0.03,0.05,0.08],[8,20]))
    return list(itertools.product([0.019,0.025,0.035,0.05],[0.03,0.05,0.08],[24,72]))
def grid(s,g):
    ex=exits(g)
    if s=="mr_regime": return [dict(r=r,k=k,d=d,tp=a,sl=b,hold=h) for r,k,d in itertools.product([25,30,35],[2.0,2.5],[0.0,0.005]) for a,b,h in ex]
    if s=="capitulation": return [dict(drop=x,r=r,d=d,tp=a,sl=b,hold=h) for x,r,d in itertools.product([0.06,0.10,0.15],[20,25],[0.0,0.01]) for a,b,h in ex]
    if s=="pb_regime": return [dict(rmin=r,tp=a,sl=b,hold=h) for r in [40,50] for a,b,h in ex]
    if s=="donchian_trend": return [dict(n=n,tp=a,sl=b,hold=h) for n in [20,55] for a,b,h in ex]
def sigs(s,df,f,p,btc_up):
    c=df.close.values; ok=~np.isnan(f["ema200"]); mode="maker"
    if s=="mr_regime":
        sig=(c<f["bbm"]-p["k"]*f["bbsd"])&(f["rsi"]<p["r"])&btc_up; lim=c*(1-p["d"])
    elif s=="capitulation":
        lb = 24 if len(c)>9000 else (8 if len(c)<6000 else 24)
        hh=pd.Series(df.high.values).rolling(lb).max().values
        sig=(c<hh*(1-p["drop"]))&(f["rsi"]<p["r"]); lim=c*(1-p["d"])
    elif s=="pb_regime":
        sig=(f["ema20"]>f["ema50"])&(f["ema50"]>f["ema200"])&(c>f["ema20"])&(f["rsi"]>p["rmin"])&btc_up; lim=f["ema20"]
    elif s=="donchian_trend":
        hh=pd.Series(df.high.values).rolling(p["n"]).max().shift(1).values
        sig=(c>hh)&(c>f["ema200"])&btc_up; lim=hh
    return np.nan_to_num(sig,nan=0).astype(bool)&ok, lim, mode
def prep(pair,g):
    df=load(pair,g); days=1100 if g==21600 else 365
    df=df[df.time>=df.time.max()-pd.Timedelta(days=days)].reset_index(drop=True); return df
def job(args):
    pair,g=args; df=prep(pair,g); b=prep("BTC-USD",g)
    b["up"]=(b.close>ema(b.close,200)).astype(int)
    btc_up=df[["time"]].merge(b[["time","up"]],on="time",how="left").up.ffill().fillna(0).values.astype(bool)
    f=features(df); n=len(df); cut=int(n*0.6); rows=[]
    for s in ["mr_regime","capitulation","pb_regime","donchian_trend"]:
        for pi,p in enumerate(grid(s,g)):
            sig,lim,mode=sigs(s,df,f,p,btc_up)
            for part,(a,bb) in (("train",(200,cut)),("test",(cut,n))):
                t=simulate(df,sig,lim,p["tp"],p["sl"],p["hold"],entry_mode=mode,i0=a,i1=bb)
                rows.append(dict(pair=pair,g=g,strat=s,pid=pi,params=json.dumps(p),part=part,**stats(t)))
    return rows
if __name__=="__main__":
    jobs=list(itertools.product(PAIRS,[900,3600,21600]))
    with Pool(7) as pool: res=pool.map(job,jobs)
    pd.DataFrame([r for rr in res for r in rr]).to_csv("./backtest/grid_results2.csv",index=False); print("done")
