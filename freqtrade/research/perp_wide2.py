"""BACKTEST ONLY. Same as perp_wide.py but with LIVE TIMING for the 4h component: a 4h fill/exit is only known when the 4h bar closes,
so 4h trade stamps are shifted +3h (onto the last 1h sub-bar) before shared-wallet slot allocation. Also tests split sleeves
(1h sleeve $100 + 4h sleeve $100, independent) which removes cross-component slot competition."""
import perp_wide as P, pandas as pd, numpy as np, multiprocessing as mp
from eng import portfolio
def comp(tf,roots,k,m,mh,fl,tag,shift):
    t=P.wick(tf,roots,k,m,mh,fl,tag)
    if shift:
        for v in t.values(): v['entry_t']+=pd.Timedelta(hours=3); v['exit_t']+=pd.Timedelta(hours=3)
    return t
def job(a):
    uni,k,m,mh,fl,ex=a; roots=P.MAJ if uni=='maj11' else list(P.D['1h'])
    _,k4,m4,mh4=ex.split('_'); A=comp('1h',roots,k,m,mh,fl,'w1h',False); B=comp('4h',roots,float(k4),float(m4),int(mh4),0.01,'w4h',True)
    tr=P.book({**A,**B}); out=[]
    for S in (3,5,8):
        out.append(P.evaluate(tr,S,dict(uni=uni,k=k,m=m,mh=mh,fl=fl,extra=ex,mode='shared',slots=S)))
    tA=P.book(A); tB=P.book(B)
    for S in (2,3,5):
        row=dict(uni=uni,k=k,m=m,mh=mh,fl=fl,extra=ex,mode='sleeves',slots=S)
        for w,(a0,b0) in P.WY.items():
            ra,Da=portfolio(tA,100,S,a0,b0); rb,Db=portfolio(tB,100,S,a0,b0); Dd=pd.concat([Da,Db]).sort_values('exit_t')
            eq=200+np.concatenate([[0],np.cumsum(Dd.pnl.values)]); pk=np.maximum.accumulate(eq); nd=(b0-a0).total_seconds()/86400
            row.update({w+'_net':round(ra['net']+rb['net'],2),w+'_n':ra['trades']+rb['trades'],w+'_days':round(100*pd.to_datetime(Dd.entry_t).dt.floor('D').nunique()/nd),w+'_mdd':round(100*((pk-eq)/pk).max(),1)})
        out.append(row)
    return out
if __name__=='__main__':
    EX=[f'w4h_{k4}_{m4}_{mh4}' for k4 in (3,4) for m4 in (2,3) for mh4 in (12,24)]
    G=[(u,k,m,mh,fl,e) for u in ('maj11','wide') for k in (3,3.5,4,5) for m in (2,3) for mh in (24,48) for fl in (0.005,0.01) for e in EX]
    rows=[]
    with mp.Pool(7) as Pl:
        for o in Pl.imap_unordered(job,G): rows+=o
    R=pd.DataFrame(rows); R.to_csv('results/perp_wide2_nov27.csv',index=False); print('done',len(R))
