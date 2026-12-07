"""Export B1 (frozen Y1 model, Y2-quantile absolute threshold) non-overlapping trade lists, same logic as audit.py, with fill-bar $vol.
Output res/trades_b1_<spec>_q<q>.csv (all candidate trades, Y2+Y3; slot allocation done later by compound.py)."""
import pandas as pd,numpy as np,lightgbm as lgb,warnings; warnings.filterwarnings('ignore')
from feat import load
K=[('d4_tp5_sl0_h48',q) for q in (0.93,0.95,0.97)]+[('d3_tp5_sl0_h48',0.97)]
DS=pd.read_parquet('res/ds2.parquet').sort_values(['pair','time']).reset_index(drop=True)
FE=[c for c in DS.columns if not c.startswith(('R_','X_','E_')) and c not in ('time','pair','slip','age_h')]
T1=pd.Timestamp('2024-11-25',tz='UTC'); H=pd.Timedelta('1h')
liq=DS.dvlog.values>=np.log10(250000/24); tm=DS.time; g=pd.factorize(DS.pair)[0]; tns=tm.values.astype('datetime64[ns]').astype(np.int64)
C=pd.read_csv('res/diag2_b1_ds2.csv')
def nonoverlap(sig,X):
    take=np.zeros(len(sig),bool); nxt=-1; lastg=-1; ex=tns+X.astype(np.int64)*3600*10**9
    for i in np.flatnonzero(sig):
        if g[i]!=lastg: nxt=-1; lastg=g[i]
        if tns[i]>nxt and X[i]>=0: take[i]=True; nxt=ex[i]
    return take
cache={}
def dvol(p):
    if p not in cache: d=load(p); cache[p]=(d.volume*d.close)
    return cache[p]
for k in sorted({k for k,_ in K}):
    mdl=lgb.Booster(model_file=f'res/b1_ds2_{k}.txt'); R=DS[f'R_{k}'].values; X=DS[f'X_{k}'].values; E=DS[f'E_{k}'].values
    valid=(~np.isnan(R))&liq; pr=np.full(len(DS),np.nan); mm=valid&(tm>=T1).values; pr[mm]=mdl.predict(DS.loc[mm,FE])
    for kk,q in K:
        if kk!=k: continue
        thr=C[(C.spec==k)&(np.isclose(C.q,q))].thr.iloc[0]
        i=np.flatnonzero(nonoverlap(valid&(pr>=thr),X))
        T=pd.DataFrame(dict(entry_t=pd.to_datetime(tm.values[i]+E[i]*H,utc=True),exit_t=pd.to_datetime(tm.values[i]+X[i]*H,utc=True),ret=R[i],pair=DS.pair.values[i],score=pr[i]))
        T['fillvol']=[dvol(p).get(t,0.0) for p,t in zip(T.pair,T.entry_t)]
        T.sort_values('entry_t').to_csv(f'res/trades_b1_{k}_q{q}.csv',index=False); print(k,q,thr,len(T),flush=True)
