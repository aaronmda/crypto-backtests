"""BACKTEST ONLY. Robustness of the train-selected 1h-only wide pick: ATR-wick L/S k4/m3/24h/floor0.5%, 3 slots, 24 CDE-perp roots."""
import perp_wide as P, pandas as pd, numpy as np
from eng import portfolio
pd.set_option('display.width',250)
ALL=list(P.D['1h'])
def run(roots,slip=0.0003,fee=0.001,fund=0.20/8760,k=4,m=3,mh=24,fl=0.005):
    parts={}
    for r in roots:
        for s in 'LS':
            d=P.D['1h'][r] if s=='L' else P.inv(P.D['1h'][r]); ap=(P.atr(d,24)/d.close).values
            x=[d[c].values.astype(np.float64) for c in ('open','high','low','close')]
            fi,fj,rr=P.sim(*x,np.nan_to_num(np.maximum(k*ap,fl)),np.nan_to_num(m*ap),mh,0.0,slip,fee)
            t=pd.DataFrame(dict(entry_t=d.time.iloc[fi].reset_index(drop=True),exit_t=d.time.iloc[fj].reset_index(drop=True),ret=rr,feefrac=2*fee))
            t['ret']-=(t.exit_t-t.entry_t).dt.total_seconds()/3600*fund; parts[(r,s,'w1h')]=t
    return P.book(parts)
rows=[]
for name,roots,kw in [('base',ALL,{}),('slip 0.10%',ALL,dict(slip=0.001)),('fee 0.15%+slip 0.10%',ALL,dict(slip=0.001,fee=0.0015)),('funding 40%/yr',ALL,dict(fund=0.4/8760)),
    ('ex HYPE/BNB/PAXG',[r for r in ALL if r not in('HYPE','BNB','PAXG')],{}),('ex ZEC',[r for r in ALL if r!='ZEC'],{}),('ex 11 majors (13 new roots only)',[r for r in ALL if r not in P.MAJ],{}),
    ('top-12 perp vol only',"BTC ETH ZEC SOL XRP BNB HYPE NEAR ADA ONDO PEPE AVAX".split(),{})]:
    row=dict(case=name); P.evaluate(run(roots,**kw),3,row); rows.append(row)
print(pd.DataFrame(rows).to_string(index=False))
r,D=portfolio(run(ALL),200,3,*P.WY['Y3']); D['mo']=pd.to_datetime(D.entry_t).dt.strftime('%Y-%m')
print('Y3 monthly:'); print(D.groupby('mo').agg(pnl=('pnl','sum'),n=('pnl','size')).round(2).T.to_string())
x=pd.to_datetime(D.entry_t).sort_values(); print('Y3 longest gap between entries:',x.diff().max())
d=pd.to_datetime(D.entry_t).dt.floor('D'); print('Y3 last 60d days-with-trade %:',round(100*d[d>=pd.Timestamp('2026-09-26',tz='UTC')].nunique()/60))
