"""BACKTEST ONLY. Leverage/compounding study for the paper perp ATR-wick books (deployed wide k4/m3/24h/fl0.5% 24 roots; original maj11 k4/m3/48h/fl1%).
Trades from perp_wide.sim (same costs: 0.10%/side + 0.03% slip, funding 20%/yr cost). Per position margin = f*equity (cash-limited), notional = lev*margin.
Liquidation approx: if max adverse excursion (from 1h high/low between fill and exit) >= 0.9/lev of entry -> lose the whole margin (+fees).
MTM DD approximated by charging each trade's MAE at its exit time (pessimistic) -> 'dd_mae'. Folds as perp_wide.WY."""
import sys; sys.path.insert(0,'lib')
import perp_wide as P, pandas as pd, numpy as np
def trades(roots,k,m,mh,fl):
    rows=[]
    for r in roots:
        for s in 'LS':
            d=P.D['1h'][r] if s=='L' else P.inv(P.D['1h'][r]); ap=(P.atr(d,24)/d.close).values
            disc=np.nan_to_num(np.maximum(k*ap,fl)); tpa=np.nan_to_num(m*ap)
            o,h,l,c=[d[x].values.astype(np.float64) for x in ('open','high','low','close')]
            fi,fj,rr=P.sim(o,h,l,c,disc,tpa,mh,0.0,0.0003,0.001)
            for a,b,ret in zip(fi,fj,rr):
                px=min(c[a-1]*(1-disc[a-1]),o[a]); mae=1-l[a:b+1].min()/px
                rows.append((d.time.iloc[a],d.time.iloc[b],ret-(d.time.iloc[b]-d.time.iloc[a]).total_seconds()/3600*P.FUND,max(mae,0),r+s))
    return pd.DataFrame(rows,columns=['entry_t','exit_t','ret','mae','pair']).sort_values(['entry_t','pair']).reset_index(drop=True)
def sim(T,slots,lev,f=None,wallet=200.0,a=None,b=None):
    T=T[(T.entry_t>=a)&(T.entry_t<b)]; cash=wallet; openp=[]; done=[]; liq=0
    for r in T.itertuples():
        keep=[]
        for o in sorted(openp,key=lambda o:o[0]):
            if o[0]<=r.entry_t: cash+=o[1]+o[2]; done.append(o)
            else: keep.append(o)
        openp=keep
        if len(openp)>=slots or any(o[3]==r.pair for o in openp): continue
        eqc=cash+sum(o[1] for o in openp); mg=min((f or 1/slots)*eqc,cash)
        if mg<1: continue
        if r.mae>=0.9/lev: pnl=-mg-0.002*mg*lev; liq+=1; maepnl=pnl
        else: pnl=mg*lev*r.ret; maepnl=-mg*lev*r.mae
        cash-=mg; openp.append((r.exit_t,mg,pnl,r.pair,maepnl))
    for o in sorted(openp,key=lambda o:o[0]): cash+=o[1]+o[2]; done.append(o)
    D=pd.DataFrame(done,columns=['exit_t','mg','pnl','pair','maepnl']).sort_values('exit_t')
    eq=wallet+np.r_[0,np.cumsum(D.pnl.values)]; pk=np.maximum.accumulate(eq); dd=((pk-eq)/pk).max()
    # pessimistic: worst point of each trade realized at its exit before booking actual pnl
    e2=wallet+np.r_[0,np.cumsum(D.pnl.values)][:-1]+D.maepnl.values; pk2=np.maximum.accumulate(np.r_[wallet,eq[1:]])[:-1]
    dd2=max(dd,((pk2-e2)/pk2).max()) if len(D) else 0
    return dict(n=len(D),end=max(cash,0),win=(D.pnl>0).mean(),dd=dd,dd_mae=dd2,liqs=liq)
if __name__=='__main__':
    rows=[]
    for nm,roots,prm in (('wide_deployed',list(P.D['1h']),(4,3,24,0.005)),('maj11_original',P.MAJ,(4,3,48,0.01))):
        T=trades(roots,*prm)
        for w,(a,b) in P.WY.items():
            for sl in (3,5,8):
                for lev in (1,2,3,5,10):
                    o=sim(T,sl,lev,a=a,b=b); o.update(book=nm,fold=w,slots=sl,lev=lev); rows.append(o); print({k:(round(v,3) if isinstance(v,float) else v) for k,v in o.items()},flush=True)
    pd.DataFrame(rows).to_csv('results/perp_lev_nov30.csv',index=False)
