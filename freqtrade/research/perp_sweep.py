"""BACKTEST ONLY. Perp-style L/S sweep on Coinbase spot candles as price proxy (11 majors).
Fees 0.10%/side + 0.03% slippage/side (both maker and taker), funding charged as a 20%/yr COST on every open hour (long and short).
Shorts = same rules on inverted prices. Portfolio $200, slots 3 (and 5), stake = free equity / free slots, 1x notional.
1h/4h: yearly folds Y1 Nov23-24, Y2 Nov24-25 (train), Y3 Nov25-Nov26 (held-out). 15m: only ~1y data -> train first half, test second half."""
import sys,json,os,numpy as np,pandas as pd,multiprocessing as mp
sys.path.insert(0,'lib'); from eng import run_pair,portfolio; from strats import F
from cands import inv,load,PAIRS
FUND=0.20/8760
SKIP={'btc_lead','rel_disc','cur_reldisc','cur_meanrev'}
def job(a):
    tf,fam,prm=a
    if fam=='tod' and tf!='1h': return None
    g,f=F[fam]; tr={}
    for p in PAIRS:
        df=D[tf][p]; b=D[tf]['BTC-USD']
        for s in 'LS':
            d2,b2=(df,b) if s=='L' else (inv(df),inv(b))
            try: ent,ext,kw=f(d2,b2,**prm)
            except Exception as e: return None
            kw=dict(kw); kw.update(mk=0.001,tk=0.001,slip=0.0003)
            t=run_pair(d2,ent.fillna(False).values,ext.fillna(False).values,**kw)
            if len(t): t['ret']=t['ret']-(t.exit_t-t.entry_t).dt.total_seconds()/3600*FUND
            tr[p+s]=t
    W=WIN15 if tf=='15m' else WINY
    out=[]
    for S in (3,5):
        row=dict(tf=tf,fam=fam,params=json.dumps(prm),slots=S)
        for k,(a0,b0) in W.items():
            r,_=portfolio(tr,200,S,a0,b0)
            row[k+'_net']=round(r['net'],2); row[k+'_n']=r['trades']; row[k+'_days']=round(r['days_with_trade']*100); row[k+'_mdd']=round(r['mdd']*100,1)
        out.append(row)
    return out
T=lambda s: pd.Timestamp(s,tz='UTC')
WINY={'Y1':(T('2023-11-22'),T('2024-11-22')),'Y2':(T('2024-11-22'),T('2025-11-22')),'Y3':(T('2025-11-22'),T('2026-11-25'))}
D={}
for tf in ('15m','1h','4h'): D[tf]={p:load(p,tf) for p in PAIRS}
t0=max(d.time.iloc[0] for d in D['15m'].values()); t1=min(d.time.iloc[-1] for d in D['15m'].values()); tm=t0+(t1-t0)/2
WIN15={'TR':(t0,tm),'TE':(tm,t1)}
if __name__=='__main__':
    jobs=[(tf,fam,p) for tf in ('15m','1h','4h') for fam,(g,f) in F.items() if fam not in SKIP for p in g]
    print(len(jobs),'jobs',flush=True)
    rows=[]
    with mp.Pool(7) as P:
        for i,o in enumerate(P.imap_unordered(job,jobs,chunksize=2)):
            if o: rows+=o
            if i%50==0: print(i,flush=True)
    R=pd.DataFrame(rows); R.to_csv('results/perp_sweep_nov27.csv',index=False); print('done',len(R))
