"""Day-8 experiment (2026-11-20): year-by-year stability of the RelDiscount6h pick (exp_d7) and its neighborhood.
Fixed family: 6h, BTC 6h close > EMA50, z-score of log(alt/BTC) over L=168 < -z, maker limit close*(1-d), 4-bar wait,
TP 6%, SL 8%, hold 72 bars. Variants z in {2.0,2.5,3.0} x d in {0,0.5%}. No parameter selection here: just checks whether
results hold in each ~1-year fold. Same pessimistic engine, per-pair $30.77 sims summed over 9 alts."""
import sys, itertools, numpy as np, pandas as pd
sys.path.insert(0,"./backtest")
from engine import load, simulate, ema
PAIRS=["DOGE-USD","XLM-USD","ETH-USD","SOL-USD","XRP-USD","AVAX-USD","LINK-USD","SUI-USD","ADA-USD"]
g,e,L=21600,50,168
btc=load("BTC-USD",g).set_index("time"); breg=btc.close>ema(btc.close,e)
D={p:load(p,g) for p in PAIRS}
FOLDS=[("F1","2023-11-01","2024-11-13"),("F2","2024-11-14","2025-11-13"),("F3","2025-11-14","2026-11-20")]
rows=[]; pp=[]
for z,d in itertools.product([2.0,2.5,3.0],[0.0,0.005]):
    res={f:[] for f,_,_ in FOLDS}
    for p,df in D.items():
        bc=btc.close.reindex(df.time).values
        lr=pd.Series(np.log(df.close.values/bc))
        zs=((lr-lr.rolling(L).mean())/lr.rolling(L).std()).values
        sig=np.nan_to_num(zs<-z).astype(bool)
        sig&=breg.reindex(df.time).fillna(False).values.astype(bool)
        i0=max(e,L)+1; sig[:i0]=False
        lim=(df.close*(1-d)).values
        t=pd.to_datetime(df.time)
        for f,a,b in FOLDS:
            idx=np.where((t>=pd.Timestamp(a,tz=t.dt.tz))&(t<=pd.Timestamp(b,tz=t.dt.tz)))[0]
            if len(idx)==0: continue
            s=max(i0,idx[0]); en=idx[-1]+1
            if s>=en: continue
            tr=simulate(df,sig,lim,0.06,0.08,72,entry_timeout=4,i0=s,i1=en)
            res[f].append(tr)
            if z==2.5 and d==0.005: pp.append(dict(pair=p,fold=f,n=len(tr),pnl=round(tr.pnl.sum(),2) if len(tr) else 0.0))
    for f,_,_ in FOLDS:
        tt=pd.concat(res[f]) if res[f] else pd.DataFrame(columns=["pnl"])
        rows.append(dict(z=z,d=d,fold=f,n=len(tt),tot=round(tt.pnl.sum(),2) if len(tt) else 0.0,
            win=round((tt.pnl>0).mean()*100,1) if len(tt) else np.nan,avg=round(tt.pnl.mean(),3) if len(tt) else np.nan))
out=pd.DataFrame(rows); out.to_csv("./backtest/exp_d8_reldisc_folds.csv",index=False)
print(out.pivot_table(index=["z","d"],columns="fold",values=["n","tot"]).to_string())
print(out[(out.z==2.5)&(out.d==0.005)].to_string(index=False))
P=pd.DataFrame(pp); print(P.pivot_table(index="pair",columns="fold",values="pnl",aggfunc="sum").to_string())
b=D["ETH-USD"]; print("data",b.time.iloc[0],b.time.iloc[-1])
# BTC regime share of bars per fold
t=pd.to_datetime(btc.index.to_series())
for f,a,b2 in FOLDS:
    m=(t>=pd.Timestamp(a,tz=t.dt.tz))&(t<=pd.Timestamp(b2,tz=t.dt.tz))
    print(f, "regime-up share", round(breg[m.values].mean()*100,1), "BTC chg %", round((btc.close[m.values].iloc[-1]/btc.close[m.values].iloc[0]-1)*100,1))
