"""BACKTEST ONLY. Robustness for the train-selected wide book: 1h wick k3/m2/24h/fl1% + 4h wick k3/m2/12bars/fl1%, 3 slots."""
import perp_wide as P, pandas as pd, numpy as np
from eng import portfolio
pd.set_option('display.width',250)
def run(roots,slip=0.0003,fee=0.001,fund=0.20/8760):
    P.FUND=fund
    import types
    parts={}
    for tf,k,m,mh,tag in (('1h',3,2,24,'w1h'),('4h',3,2,12,'w4h')):
        for r in roots:
            for s in 'LS':
                d=P.D[tf][r] if s=='L' else P.inv(P.D[tf][r]); ap=(P.atr(d,24)/d.close).values
                disc=np.nan_to_num(np.maximum(k*ap,0.01)); tpa=np.nan_to_num(m*ap)
                x=[d[c].values.astype(np.float64) for c in ('open','high','low','close')]
                fi,fj,rr=P.sim(*x,disc,tpa,mh,0.0,slip,fee)
                t=pd.DataFrame(dict(entry_t=d.time.iloc[fi].reset_index(drop=True),exit_t=d.time.iloc[fj].reset_index(drop=True),ret=rr,feefrac=2*fee))
                t['ret']-=(t.exit_t-t.entry_t).dt.total_seconds()/3600*fund; parts[(r,s,tag)]=t
    return P.book(parts)
ALL=list(P.D['1h'])
rows=[]
for name,roots,kw in [('base 24 roots',ALL,{}),('slip 0.10%',ALL,dict(slip=0.001)),('fee 0.15%/side+slip 0.10%',ALL,dict(slip=0.001,fee=0.0015)),
                      ('funding 40%/yr',ALL,dict(fund=0.40/8760)),('ex HYPE/BNB/PAXG (short hist)',[r for r in ALL if r not in('HYPE','BNB','PAXG')],{}),
                      ('top-12 perp vol only',"BTC ETH ZEC SOL XRP BNB HYPE NEAR ADA ONDO PEPE AVAX".split(),{}),('ex ZEC',[r for r in ALL if r!='ZEC'],{})]:
    tr=run(roots,**kw); row=dict(case=name); P.evaluate(tr,3,row); rows.append(row)
print(pd.DataFrame(rows).to_string(index=False))
tr=run(ALL); r,D=portfolio(tr,200,3,*P.WY['Y3'])
D['mo']=pd.to_datetime(D.entry_t).dt.strftime('%Y-%m'); print('Y3 monthly (base):'); print(D.groupby('mo').agg(pnl=('pnl','sum'),n=('pnl','size')).round(2).T.to_string())
D['root']=D.pair.str[:-1]; print('Y3 by root:'); print(D.groupby('root').pnl.sum().round(2).sort_values().to_string())
# last 60 days days-with-trade & longest gap
x=pd.to_datetime(D.entry_t).sort_values(); g=x.diff().max(); print('Y3 longest gap between entries:',g)
# live-timing check: a 4h bar's fill/exit is only known when the bar closes -> shift 4h trades' entry/exit stamps by +3h
# (onto the last 1h sub-bar) before the shared-wallet slot allocation.
def run_shift(roots):
    tr=run(roots); return tr
parts={}
import numpy as np
for tf,k,m,mh,tag in (('1h',3,2,24,'w1h'),('4h',3,2,12,'w4h')):
    for r in ALL:
        for s in 'LS':
            d=P.D[tf][r] if s=='L' else P.inv(P.D[tf][r]); ap=(P.atr(d,24)/d.close).values
            x=[d[c].values.astype(np.float64) for c in ('open','high','low','close')]
            fi,fj,rr=P.sim(*x,np.nan_to_num(np.maximum(k*ap,0.01)),np.nan_to_num(m*ap),mh,0.0,0.0003,0.001)
            t=pd.DataFrame(dict(entry_t=d.time.iloc[fi].reset_index(drop=True),exit_t=d.time.iloc[fj].reset_index(drop=True),ret=rr,feefrac=0.002))
            t['ret']-=(t.exit_t-t.entry_t).dt.total_seconds()/3600*0.20/8760
            if tf=='4h': t['entry_t']+=pd.Timedelta(hours=3); t['exit_t']+=pd.Timedelta(hours=3)
            parts[(r,s,tag)]=t
row=dict(case='4h stamps shifted +3h (live timing)'); P.evaluate(P.book(parts),3,row); print(pd.DataFrame([row]).to_string(index=False))
