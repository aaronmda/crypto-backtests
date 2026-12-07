"""Portfolio sim of the candidate: one position at a time across pairs, whole account per trade, 1h bars."""
import sys, numpy as np, pandas as pd, json, itertools
sys.path.insert(0,"./backtest")
import engine
from engine import *; from strategies import features
PAIRS=["DOGE-USD","XLM-USD","BTC-USD","ETH-USD","SOL-USD","XRP-USD","AVAX-USD","LINK-USD","SUI-USD","ADA-USD"]
def build(g=3600, days=365):
    b=load("BTC-USD",g); b=b[b.time>=b.time.max()-pd.Timedelta(days=days)]
    T=b.time.reset_index(drop=True); bfull=load("BTC-USD",g); up=(bfull.close>ema(bfull.close,200)); up.index=bfull.time
    D={}
    for p in PAIRS:
        df=load(p,g); f=features(df); x=df.copy()
        for k in ("bbm","bbsd","rsi","ema200"): x[k]=f[k]
        x=x.set_index("time").reindex(T).ffill(); D[p]=x
    return T, up.reindex(T).fillna(False).values, D
def run(T,btcup,D,r=30,k=2.0,d=0.005,tp=0.035,sl=0.08,hold=72,timeout=4,slip=0.001,a=200,b=None,eq0=30.77,maker=0.005,taker=0.009,regime=True):
    n=len(T); b=n if b is None else b; eq=eq0; tr=[]; i=a
    P={p:{c:D[p][c].values for c in ("open","high","low","close","bbm","bbsd","rsi","ema200")} for p in D}
    while i<b-1:
        cands=[]
        if (btcup[i] or not regime):
            for p,x in P.items():
                c=x["close"][i]
                if c < x["bbm"][i]-k*x["bbsd"][i] and x["rsi"][i]<r and not np.isnan(x["ema200"][i]):
                    cands.append((x["rsi"][i],p))
        if not cands: i+=1; continue
        _,p=min(cands); x=P[p]; L=min(x["close"][i]*(1-d), x["open"][i+1]); fb=None
        for j in range(i+1,min(i+1+timeout,b)):
            if x["low"][j]<L: fb=j; break
        if fb is None: i+=1; continue
        notional=eq/(1+maker); q=notional/L; tpp=L*(1+tp); slp=L*(1-sl); ex=None
        for j in range(fb,min(fb+hold+1,b)):
            if x["low"][j]<=slp: ex=(min(x["open"][j],slp) if j>fb else slp)*(1-slip); rs="SL"; fo=taker; break
            if j>fb and x["high"][j]>tpp: ex=tpp; rs="TP"; fo=maker; break
        if ex is None: j=min(fb+hold,b-1); ex=x["close"][j]*(1-slip); rs="TIME"; fo=taker
        pnl=q*ex*(1-fo)-notional*(1+maker); eq+=pnl; tr.append((T[i],p,T[fb],T[j],L,ex,rs,pnl,eq)); i=j+1
    return pd.DataFrame(tr,columns=["signal","pair","entry_t","exit_t","entry","exit","reason","pnl","equity"])
if __name__=="__main__":
    T,btcup,D=build(); n=len(T); cut=int(n*0.6)
    base=dict(r=30,k=2.0,d=0.005,tp=0.035,sl=0.08,hold=72)
    print("Candidate portfolio (one position at a time), 1h bars, 365d")
    for name,(a,b) in {"train(first 60%)":(200,cut),"test(last 40%)":(cut,n),"full":(200,n)}.items():
        t=run(T,btcup,D,a=a,b=b,**base); s=stats(t); print(f"  {name:18s}",s, f"{T[a].date()}..{T[b-1].date()}")
    t=run(T,btcup,D,**base); t.to_csv("./backtest/candidate_trades_full.csv",index=False)
    print("  no-regime-filter full:",stats(run(T,btcup,D,regime=False,**base)))
    print("  ZERO fees/slip full (gross edge):",stats(run(T,btcup,D,maker=0,taker=0,slip=0,**base)))
    print("  taker-entry-equivalent fees (0.9/0.9):",stats(run(T,btcup,D,maker=0.009,taker=0.009,**base)))
    print("\nQuarterly walk-forward (fixed params, never refit):")
    q=n//4
    for z in range(4):
        a=max(200,z*q); b=(z+1)*q if z<3 else n; t=run(T,btcup,D,a=a,b=b,**base); print(f"  Q{z+1} {T[a].date()}..{T[b-1].date()}",stats(t))
    print("\nParameter sensitivity on TEST (neighbors of base):")
    for key,vals in dict(r=[25,30,35],k=[1.5,2.0,2.5],d=[0.0,0.005,0.01],tp=[0.025,0.035,0.05],sl=[0.05,0.08,0.12],hold=[24,72,120]).items():
        out=[]
        for v in vals:
            p=dict(base); p[key]=v; s=stats(run(T,btcup,D,a=cut,b=n,**p)); out.append(f"{v}: n={s['trades']} tot=${s['total']} avg={s['avg']}")
        print(f"  {key}: "+" | ".join(out))
