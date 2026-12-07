"""Day-12 experiment (2026-11-24): ENTRY sensitivity of RelDiscount6h with fixed paper exits (TP 6%, SL 8%, hold 72 bars),
BTC 6h>EMA50, 4-bar maker wait. Grid z {2.0,2.5,3.0} x limit discount d {0.25,0.5,1.0%} x lookback L {84,168,336}.
Same 3 ~1-year folds, per-pair $30.77 sims summed over 9 alts. Robustness check only (no re-selection). BACKTEST."""
import sys, itertools, numpy as np, pandas as pd
sys.path.insert(0,"./backtest")
from engine import load, simulate, ema
PAIRS=["DOGE-USD","XLM-USD","ETH-USD","SOL-USD","XRP-USD","AVAX-USD","LINK-USD","SUI-USD","ADA-USD"]
g,e=21600,50; tp,sl,h=0.06,0.08,72
btc=load("BTC-USD",g).set_index("time"); breg=btc.close>ema(btc.close,e)
FOLDS=[("F1","2023-11-01","2024-11-13"),("F2","2024-11-14","2025-11-13"),("F3","2025-11-14","2026-11-20")]
data=[]
for p in PAIRS:
    df=load(p,g); bc=btc.close.reindex(df.time).values
    lr=pd.Series(np.log(df.close.values/bc)); rg=breg.reindex(df.time).fillna(False).values.astype(bool)
    data.append((df,lr,rg,pd.to_datetime(df.time)))
rows=[]
for z,d,L in itertools.product([2.0,2.5,3.0],[0.0025,0.005,0.01],[84,168,336]):
    prep=[]
    for df,lr,rg,t in data:
        zs=((lr-lr.rolling(L).mean())/lr.rolling(L).std()).values
        sig=np.nan_to_num(zs<-z).astype(bool)&rg; i0=max(e,L)+1; sig[:i0]=False
        prep.append((df,sig,(df.close*(1-d)).values,t,i0))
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
        rows.append(dict(z=z,d=d,L=L,fold=f,n=len(tt),tot=round(tt.pnl.sum(),2) if len(tt) else 0.0))
out=pd.DataFrame(rows); out.to_csv("./backtest/exp_d12_reldisc_entries.csv",index=False)
pv=out.pivot_table(index=["z","d","L"],columns="fold",values="tot"); nv=out.pivot_table(index=["z","d","L"],columns="fold",values="n")
pv["n_all"]=nv.sum(axis=1); pv["all_pos"]=(pv[["F1","F2","F3"]]>0).all(axis=1); pv["sum"]=pv[["F1","F2","F3"]].sum(axis=1)
print(pv.to_string()); print("combos positive in all 3 folds:",int(pv.all_pos.sum()),"of",len(pv))
