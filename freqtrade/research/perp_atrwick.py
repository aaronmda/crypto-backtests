"""BACKTEST ONLY. Perp L/S ATR-scaled wick catcher on 11 majors (spot candles as perp price proxy), 1h and 15m bars.
Each bar: resting post-only bid k*ATR%(24) below last close (and offer k*ATR% above for the short side, via inverted prices),
TP = m*ATR% (at entry) , time stop mh bars (taker), optional stop. 0.10%/side + 0.03% slip, 20%/yr funding cost. $200.
1h: Y1/Y2 train, Y3 held-out. 15m (~1y): first half train / second half test."""
import sys,json,itertools,numpy as np,pandas as pd,numba as nb,multiprocessing as mp
sys.path.insert(0,'lib'); from eng import portfolio; from ind import atr
from cands import inv,load,PAIRS
FUND=0.20/8760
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
D={tf:{p:load(p,tf) for p in PAIRS} for tf in ('1h','15m')}
T=lambda s: pd.Timestamp(s,tz='UTC')
WY={'Y1':(T('2023-11-22'),T('2024-11-22')),'Y2':(T('2024-11-22'),T('2025-11-22')),'Y3':(T('2025-11-22'),T('2026-11-25'))}
a0=max(d.time.iloc[0] for d in D['15m'].values()); a1=min(d.time.iloc[-1] for d in D['15m'].values()); am=a0+(a1-a0)/2
W15={'TR':(a0,am),'TE':(am,a1)}
def job(a):
    tf,k,m,mh,sl,fl=a; tr={}; hrs=1 if tf=='1h' else 0.25
    for p in PAIRS:
        for s in 'LS':
            d=D[tf][p] if s=='L' else inv(D[tf][p]); ap=(atr(d,24)/d.close).values
            disc=np.nan_to_num(np.maximum(k*ap,fl)); tpa=np.nan_to_num(m*ap)
            x=[d[c].values.astype(np.float64) for c in ('open','high','low','close')]
            fi,fj,r=sim(*x,disc,tpa,mh,sl,0.0003,0.001)
            t=pd.DataFrame(dict(entry_t=d.time.iloc[fi].reset_index(drop=True),exit_t=d.time.iloc[fj].reset_index(drop=True),ret=r,feefrac=0.002))
            t['ret']-= (t.exit_t-t.entry_t).dt.total_seconds()/3600*FUND; tr[p+s]=t
    out=[]
    for S in (3,5,10):
        row=dict(tf=tf,k=k,m=m,mh=mh,sl=sl,fl=fl,slots=S)
        for w,(x0,x1) in (WY if tf=='1h' else W15).items():
            r,_=portfolio(tr,200,S,x0,x1); row.update({w+'_net':round(r['net'],2),w+'_n':r['trades'],w+'_days':round(r['days_with_trade']*100),w+'_mdd':round(r['mdd']*100,1)})
        out.append(row)
    return out
if __name__=='__main__':
    G=[(tf,k,m,mh,sl,fl) for tf in ('1h','15m') for k in (2,3,4,5) for m in (1,2,3) for mh in ((12,48) if tf=='1h' else (16,96)) for sl in (0.0,0.05) for fl in (0.005,0.01)]
    rows=[]
    with mp.Pool(7) as P:
        for o in P.imap_unordered(job,G): rows+=o
    R=pd.DataFrame(rows); R.to_csv('results/perp_atrwick_nov27.csv',index=False); pd.set_option('display.width',260)
    H=R[R.tf=='1h'].copy(); H['trmin']=H[['Y1_net','Y2_net']].min(axis=1)
    print('1h train-pos',((H.Y1_net>0)&(H.Y2_net>0)).sum(),'of',len(H)); print(H.sort_values('trmin',ascending=False).head(15).drop(columns=['tf']).to_string(index=False))
    print('1h daily-ish Y2_days>=60, by trmin:'); print(H[H.Y2_days>=60].sort_values('trmin',ascending=False).head(8).drop(columns=['tf']).to_string(index=False))
    Q=R[R.tf=='15m']; print('15m TR>0',(Q.TR_net>0).sum(),'of',len(Q),' TR>0&TE>0',((Q.TR_net>0)&(Q.TE_net>0)).sum())
    print(Q.sort_values('TR_net',ascending=False).head(10)[['k','m','mh','sl','fl','slots','TR_net','TR_days','TE_net','TE_n','TE_days','TE_mdd']].to_string(index=False))
