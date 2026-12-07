"""BACKTEST ONLY. Goal: raise days-with-a-trade of the 1h ATR-wick L/S (k4/m3/48h/floor1%) without losing held-out edge.
Same engine/cost model as perp_atrwick.py: post-only bid k*ATR%(24) below close (offer above via inverted prices), TP m*ATR%,
time stop mh bars (taker+slip), 0.10%/side + 0.03% slip, funding = 20%/yr COST every open hour (long and short). $200 wallet.
Spot Coinbase candles (data_wide/, public) as perp price proxy. Folds: Y1 Nov23-24, Y2 Nov24-25 = TRAIN; Y3 Nov25-Nov26 = HELD-OUT.
Universes: maj11 (current bot) / wide = spot proxies of all 24 listed CDE perps with data (alts only from late 2024 -> Y1 is majors-heavy).
Ideas: A) wider universe, more slots; B) + 4h ATR-wick sharing wallet; C) + 4h EMA 9/200 L/S sharing wallet.
Combo books block the same root+side across components (no doubled exposure). Selection uses TRAIN folds only."""
import sys,json,itertools,os,numpy as np,pandas as pd,multiprocessing as mp
sys.path.insert(0,'lib'); from eng import portfolio,run_pair; from ind import atr,ema
from cands import inv
import numba as nb
@nb.njit(cache=True)
def sim(o,h,l,c,disc,tpa,mh,sl,slip,fee):
    n=len(o); fi=np.empty(n,np.int64); fj=np.empty(n,np.int64); rr=np.empty(n); k=0; i=0
    while i<n-2:
        d=disc[i]
        if not d>0: i+=1; continue
        L=min(c[i]*(1-d),o[i+1])
        if not l[i+1]<L: i+=1; continue
        fb=i+1; px=L; tpp=px*(1+tpa[i]); slp=px*(1-sl); j=fb; ex=0.0; jj=n-1; done=False
        while j<n:
            if sl>0 and l[j]<=slp: ex=(min(o[j],slp) if j>fb else slp)*(1-slip); jj=j; done=True; break
            if j>fb and h[j]>tpp: ex=tpp; jj=j; done=True; break
            if j-fb>=mh: ex=c[j]*(1-slip); jj=j; done=True; break
            j+=1
        if not done: ex=c[n-1]*(1-slip); jj=n-1
        rr[k]=(ex/px)*(1-fee)/(1+fee)-1; fi[k]=fb; fj[k]=jj; k+=1; i=jj+1
    return fi[:k],fj[:k],rr[:k]
FUND=0.20/8760
MAJ="BTC ETH SOL XRP DOGE ADA LINK AVAX SUI XLM LTC".split()
WIDE=MAJ+"ZEC BNB PAXG BCH HYPE AAVE NEAR ONDO DOT ENA HBAR PEPE SHIB".split()
def ld(r,tf):
    f=f"data_wide/data/{r}-USD_3600.csv"
    if not os.path.exists(f): return None
    df=pd.read_csv(f,parse_dates=['time'])
    if tf=='4h': df=df.set_index('time').resample('4h').agg(dict(open='first',high='max',low='min',close='last',volume='sum')).dropna().reset_index()
    return df[['time','open','high','low','close','volume']].reset_index(drop=True)
D={tf:{r:d for r in WIDE if (d:=ld(r,tf)) is not None} for tf in ('1h','4h')}
T=lambda s: pd.Timestamp(s,tz='UTC')
WY={'Y1':(T('2023-11-22'),T('2024-11-22')),'Y2':(T('2024-11-22'),T('2025-11-22')),'Y3':(T('2025-11-22'),T('2026-11-25'))}
def wick(tf,roots,k,m,mh,fl,tag):
    out={}
    for r in roots:
        for s in 'LS':
            d=D[tf][r] if s=='L' else inv(D[tf][r]); ap=(atr(d,24)/d.close).values
            disc=np.nan_to_num(np.maximum(k*ap,fl)); tpa=np.nan_to_num(m*ap)
            x=[d[c].values.astype(np.float64) for c in ('open','high','low','close')]
            fi,fj,rr=sim(*x,disc,tpa,mh,0.0,0.0003,0.001)
            t=pd.DataFrame(dict(entry_t=d.time.iloc[fi].reset_index(drop=True),exit_t=d.time.iloc[fj].reset_index(drop=True),ret=rr,feefrac=0.002))
            t['ret']-=(t.exit_t-t.entry_t).dt.total_seconds()/3600*FUND; out[(r,s,tag)]=t
    return out
def emax(roots,f=9,s_=200):
    out={}
    for r in roots:
        for s in 'LS':
            d=D['4h'][r] if s=='L' else inv(D['4h'][r]); a=ema(d.close,f); z=ema(d.close,s_)
            ent=(a>z)&(a.shift()<=z.shift()); ext=(a<z)&(a.shift()>=z.shift())
            t=run_pair(d,ent.fillna(False).values,ext.fillna(False).values,entry_mode=0,mk=0.001,tk=0.001,slip=0.0003)
            if len(t): t['ret']=t['ret']-(t.exit_t-t.entry_t).dt.total_seconds()/3600*FUND
            out[(r,s,'ema4h')]=t
    return out
def book(parts):
    """merge components; key = root+side so a root/side can only be held once across components."""
    tr={}
    for k,t in parts.items():
        key=k[0]+k[1]; tr[key]=pd.concat([tr[key],t]).sort_values('entry_t').reset_index(drop=True) if key in tr else t
    return tr
def evaluate(tr,slots,row):
    for w,(a,b) in WY.items():
        r,_=portfolio(tr,200,slots,a,b)
        row.update({w+'_net':round(r['net'],2),w+'_n':r['trades'],w+'_days':round(r['days_with_trade']*100),w+'_mdd':round(r['mdd']*100,1)})
    return row
def job(a):
    uni,k,m,mh,fl,extra=a; roots=MAJ if uni=='maj11' else list(D['1h'])
    parts=wick('1h',roots,k,m,mh,fl,'w1h')
    if extra and extra.startswith('w4h'):
        _,k4,m4,mh4=extra.split('_'); parts.update(wick('4h',roots,float(k4),float(m4),int(mh4),0.01,'w4h'))
    elif extra=='ema4h': parts.update(emax(roots))
    tr=book(parts); out=[]
    for S in (3,5,8,10):
        out.append(evaluate(tr,S,dict(uni=uni,k=k,m=m,mh=mh,fl=fl,extra=extra or '-',slots=S)))
    return out
if __name__=='__main__':
    print({tf:len(v) for tf,v in D.items()}, 'wide roots:',list(D['1h']))
    EX=[None,'ema4h']+[f'w4h_{k4}_{m4}_{mh4}' for k4 in (3,4) for m4 in (2,3) for mh4 in (12,24)]
    G=[(u,k,m,mh,fl,e) for u in ('maj11','wide') for k in (3,3.5,4,5) for m in (2,3) for mh in (24,48) for fl in (0.005,0.01) for e in EX]
    print(len(G),'jobs',flush=True); rows=[]
    with mp.Pool(7) as P:
        for i,o in enumerate(P.imap_unordered(job,G)):
            rows+=o
            if i%50==0: print(i,flush=True)
    R=pd.DataFrame(rows); R.to_csv('results/perp_wide_nov27.csv',index=False); print('done',len(R))
