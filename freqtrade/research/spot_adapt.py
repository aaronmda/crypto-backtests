"""BACKTEST ONLY. Spot (Coinbase US Intro 0.5% maker / 0.9% taker + measured $200 impact slippage on taker exits, min 5bp).
Adaptive WickCatcher on the wide universe (all Coinbase USD pairs we hold 1h data for, excl. stables/PAXG/thin):
  atr : resting post-only bid k*ATR%(24 bars) below last 1h close (floor fl), TP = fixed tp, time stop mh.
  q   : bid at the pair's own q-quantile of past 30d hourly (low/prev close - 1) moves (adaptive drop threshold), floor fl.
Portfolio: $200, one resting bid per pair (slots = #pairs) and also 10 slots. Train Y1+Y2 (Nov23-Nov25), held-out Y3 (Nov25-Nov26)."""
import sys,json,os,itertools,numpy as np,pandas as pd,numba as nb,multiprocessing as mp
sys.path.insert(0,'lib'); from eng import portfolio; from ind import atr
EX={'MOG-USD','PAXG-USD','KEYCAT-USD','PEARL-USD','AUDD-USDC','EURC-USDC','TGBP-USDC','USDC-EUR','USDT-USDC','XSGD-USDC'}
PAIRS=sorted(f[:-9] for f in os.listdir('data') if f.endswith('_3600.csv') and f[:-9] not in EX)
SP=json.load(open('data/spreads_now.json'))
@nb.njit(cache=True)
def sim(o,h,l,c,disc,tp,mh,sl,slip,mk,tk):
    n=len(o); fi=np.empty(n,np.int64); fj=np.empty(n,np.int64); rr=np.empty(n); ff=np.empty(n); k=0; i=0
    while i<n-2:
        d=disc[i]
        if not d>0: i+=1; continue
        L=min(c[i]*(1-d),o[i+1])
        if not l[i+1]<L: i+=1; continue
        fb=i+1; px=L; tpp=px*(1+tp); slp=px*(1-sl); j=fb; ex=0.0; fo=tk; jj=n-1; done=False
        while j<n:
            if sl>0 and l[j]<=slp: ex=(min(o[j],slp) if j>fb else slp)*(1-slip); fo=tk; jj=j; done=True; break
            if j>fb and h[j]>tpp: ex=tpp; fo=mk; jj=j; done=True; break
            if j-fb>=mh: ex=c[j]*(1-slip); fo=tk; jj=j; done=True; break
            j+=1
        if not done: ex=c[n-1]*(1-slip); jj=n-1
        rr[k]=(ex/px)*(1-fo)/(1+mk)-1; ff[k]=mk+(ex/px)*fo; fi[k]=fb; fj[k]=jj; k+=1; i=jj+1
    return fi[:k],fj[:k],rr[:k],ff[:k]
D={}
for p in PAIRS:
    d=pd.read_csv(f'data/{p}_3600.csv',parse_dates=['time']).sort_values('time').reset_index(drop=True)
    d['atrp']=atr(d,24)/d.close; d['dn']=d.low/d.close.shift()-1; D[p]=d
def trades(mode,k,fl,tp,mh,sl):
    tr={}
    for p,d in D.items():
        if mode=='atr': disc=np.maximum(k*d.atrp.values,fl)
        else: disc=np.maximum(-d.dn.rolling(720,min_periods=240).quantile(k).shift().values,fl)
        disc=np.nan_to_num(disc,nan=0.0)
        slip=max(5.0,SP.get(p,{}).get('impact200_bps',20.0))/1e4
        a=[d[x].values.astype(np.float64) for x in ('open','high','low','close')]
        fi,fj,r,f=sim(*a,disc,tp,mh,sl,slip,0.005,0.009)
        tr[p]=pd.DataFrame(dict(entry_t=d.time.iloc[fi].reset_index(drop=True),exit_t=d.time.iloc[fj].reset_index(drop=True),ret=r,feefrac=f))
    return tr
T=lambda s: pd.Timestamp(s,tz='UTC')
W={'Y1':(T('2023-11-22'),T('2024-11-22')),'Y2':(T('2024-11-22'),T('2025-11-22')),'Y3':(T('2025-11-22'),T('2026-11-25'))}
def job(a):
    mode,k,fl,tp,mh,sl=a; tr=trades(*a); out=[]
    for S in (len(tr),10):
        row=dict(mode=mode,k=k,fl=fl,tp=tp,mh=mh,sl=sl,slots=S)
        for w,(x,y) in W.items():
            r,_=portfolio(tr,200,S,x,y); row[w+'_net']=round(r['net'],2); row[w+'_n']=r['trades']; row[w+'_days']=round(r['days_with_trade']*100); row[w+'_mdd']=round(r['mdd']*100,1)
        out.append(row)
    return out
if __name__=='__main__':
    print(len(PAIRS),'pairs',flush=True)
    G=[('atr',k,fl,tp,mh,sl) for k in (2,3,4,5,6) for fl in (0.02,0.03) for tp in (0.03,0.05) for mh in (48,96) for sl in (0.0,)]
    G+=[('q',q,fl,tp,mh,sl) for q in (0.005,0.01,0.02,0.03) for fl in (0.02,0.03) for tp in (0.03,0.05) for mh in (48,96) for sl in (0.0,)]
    rows=[]
    with mp.Pool(7) as P:
        for o in P.imap_unordered(job,G): rows+=o
    R=pd.DataFrame(rows); R.to_csv('results/spot_adapt_nov27.csv',index=False)
    R['trmin']=R[['Y1_net','Y2_net']].min(axis=1); pd.set_option('display.width',250)
    print(R.sort_values('trmin',ascending=False).head(25).to_string(index=False))
    print('\nY3_days>=50:'); print(R[R.Y3_days>=50].sort_values('trmin',ascending=False).head(10).to_string(index=False))
