"""BACKTEST ONLY. Stress tests for the chosen growth config: d4/tp5/48h, q.93 abs thr 0.9183959, 8 slots, 15% of equity per trade, compounding, liq cap fillvol/20."""
from compound import *
T=pd.read_csv('res/trades_b1_d4_tp5_sl0_h48_q0.93.csv',parse_dates=['entry_t','exit_t'])
rows=[]
for fold,a,b in (('y2',T1,T2),('y3',T2,TE)):
    S=T[(T.entry_t>=a)&(T.entry_t<b)].copy()
    top=S.pair.value_counts().index[:3]
    S2=S.copy(); S2['ret']=S2.ret-0.002*(S2.ret<0.045)
    S3=S.copy(); S3['ret']=S3.ret-0.004*(S3.ret<0.045)
    for nm,X,kw in (('base',S,{}),('2x taker slip (+0.2%)',S2,{}),('3x taker slip (+0.4%)',S3,{}),('ex top-3 pairs',S[~S.pair.isin(top)],{}),
                    ('liq cap 2% of bar $vol',S,dict(liqdiv=50.0)),('liq cap 1% of bar $vol',S,dict(liqdiv=100.0)),('stake cap $500',S,dict(cap=500.0)),('f=0.12',S,dict(f=0.12)),('f=0.18',S,dict(f=0.18)),('slots 6 f=.15',S,dict(slots=6)),('slots 10 f=.15',S,dict(slots=10))):
        sl=kw.pop('slots',8); f=kw.pop('f',0.15)
        D,end=sim(X,sl,f,order=AUD,**kw); eq,dd=mtm(D,200.0,a,b+pd.Timedelta('3D'),'comp')
        M=eq.resample('1ME').last(); mr=M.pct_change(); mr.iloc[0]=M.iloc[0]/200-1
        rows.append(dict(fold=fold,case=nm,n=len(D),win=(D.ret>0).mean(),end=end,mdd_mtm=dd,neg_months=int((mr<0).sum()),worst_month=mr.min(),max_stake=D.stake.max(),**boot(eq)))
        print({k:(round(v,3) if isinstance(v,float) else v) for k,v in rows[-1].items()},flush=True)
pd.DataFrame(rows).to_csv('res/compound_stress.csv',index=False)
# combined Y2+Y3 bootstrap (2y of daily MTM returns), 1-year horizon
S=T[(T.entry_t>=T1)&(T.entry_t<TE)]; D,end=sim(S,8,0.15,order=AUD); eq,dd=mtm(D,200.0,T1,TE+pd.Timedelta('3D'),'comp')
print('Y2+Y3 continuous: end',round(end,2),'mdd',round(dd,3),boot(eq,n=8000))
