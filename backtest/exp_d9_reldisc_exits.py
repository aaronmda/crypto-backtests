"""Day-9 experiment (2026-11-21): exit sensitivity of RelDiscount6h (z=2.5, d=0.5%, L=168, BTC 6h>EMA50, 4-bar maker wait).
Grid TP {4,6,8%} x SL {6,8,12%} x hold {36,72} bars, per ~1-year fold. Robustness check only (no selection). Same pessimistic engine,
per-pair $30.77 sims summed over 9 alts."""
import sys, itertools, numpy as np, pandas as pd
sys.path.insert(0,"./backtest")
from engine import load, simulate, ema
PAIRS=["DOGE-USD","XLM-USD","ETH-USD","SOL-USD","XRP-USD","AVAX-USD","LINK-USD","SUI-USD","ADA-USD"]
g,e,L,z,d=21600,50,168,2.5,0.005
btc=load("BTC-USD",g).set_index("time"); breg=btc.close>ema(btc.close,e)
FOLDS=[("F1","2023-11-01","2024-11-13"),("F2","2024-11-14","2025-11-13"),("F3","2025-11-14","2026-11-20")]
prep=[]
for p in PAIRS:
    df=load(p,g); bc=btc.close.reindex(df.time).values
    lr=pd.Series(np.log(df.close.values/bc)); zs=((lr-lr.rolling(L).mean())/lr.rolling(L).std()).values
    sig=np.nan_to_num(zs<-z).astype(bool)&breg.reindex(df.time).fillna(False).values.astype(bool)
    i0=max(e,L)+1; sig[:i0]=False; lim=(df.close*(1-d)).values; t=pd.to_datetime(df.time)
    prep.append((df,sig,lim,t,i0))
rows=[]
for tp,sl,h in itertools.product([0.04,0.06,0.08],[0.06,0.08,0.12],[36,72]):
    for f,a,b in FOLDS:
        trs=[]
        for df,sig,lim,t,i0 in prep:
            idx=np.where((t>=pd.Timestamp(a,tz=t.dt.tz))&(t<=pd.Timestamp(b,tz=t.dt.tz)))[0]
            if len(idx)==0: continue
            s=max(i0,idx[0]); en=idx[-1]+1
            if s>=en: continue
            tr=simulate(df,sig,lim,tp,sl,h,entry_timeout=4,i0=s,i1=en)
            if len(tr): trs.append(tr)
        tt=pd.concat(trs) if trs else pd.DataFrame(columns=["pnl"])
        rows.append(dict(tp=tp,sl=sl,hold=h,fold=f,n=len(tt),tot=round(tt.pnl.sum(),2) if len(tt) else 0.0,
                         win=round((tt.pnl>0).mean()*100,1) if len(tt) else np.nan))
out=pd.DataFrame(rows); out.to_csv("./backtest/exp_d9_reldisc_exits.csv",index=False)
pv=out.pivot_table(index=["tp","sl","hold"],columns="fold",values="tot"); pv["all_pos"]=(pv>0).all(axis=1); pv["sum"]=pv[["F1","F2","F3"]].sum(axis=1)
print(pv.to_string()); print("combos positive in all 3 folds:",int(pv.all_pos.sum()),"of",len(pv))

