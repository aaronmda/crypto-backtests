"""BACKTEST ONLY. Compounding / sizing study for the premove B1 rule on fixed trade lists (res/trades_b1_*.csv from export_trades.py).
Event sim: entries/exits in time order; stake set at entry. MTM equity hourly (approx: open positions marked close_t/close_fillbar, realized at exit).
Liquidity cap: stake <= fillbar $vol / 20 (same 20x rule as audit.py). Spot = no leverage: total exposure <= equity (cash-limited).
Modes: fixed (stake=wallet/slots, = audit.py), comp (stake = f * equity at entry, equity = cash + open stakes at cost)."""
import pandas as pd,numpy as np,sys,json
from feat import load
T1=pd.Timestamp('2024-11-25',tz='UTC'); T2=pd.Timestamp('2025-11-25',tz='UTC'); TE=pd.Timestamp('2026-11-29',tz='UTC')
PC={}
def closes(p):
    if p not in PC: PC[p]=load(p).close
    return PC[p]
def sim(T,slots,f=None,wallet=200.0,mode='comp',liqdiv=20.0,cap=None,order=None):
    T=T.sort_values('entry_t').reset_index(drop=True) if order is None else order(T); cash=wallet; openp=[]; done=[]
    for r in T.itertuples():
        keep=[]
        for o in sorted(openp,key=lambda o:o['exit_t']):
            if o['exit_t']<=r.entry_t: cash+=o['stake']*(1+o['ret']); done.append(o)
            else: keep.append(o)
        openp=keep
        if len(openp)>=slots or any(o['pair']==r.pair for o in openp): continue
        eqc=cash+sum(o['stake'] for o in openp)
        st=wallet/slots if mode=='fixed' else (f if f else 1.0/slots)*eqc
        if mode!='fixed': st=min(st,cash)
        st=min(st,r.fillvol/liqdiv) if liqdiv else st
        if cap: st=min(st,cap)
        if st<1.0: continue
        cash-=st if mode!='fixed' else 0.0
        openp.append(dict(entry_t=r.entry_t,exit_t=r.exit_t,pair=r.pair,stake=st,ret=r.ret))
    for o in sorted(openp,key=lambda o:o['exit_t']): cash+=o['stake']*(1+o['ret']); done.append(o)
    D=pd.DataFrame(done)
    if mode=='fixed': end=wallet+(D.stake*D.ret).sum()
    else: end=cash
    return D,end
def mtm(D,wallet,a,b,mode):
    """hourly equity: start wallet; realized pnl at exits; open marked at close_t/close_fill-1."""
    idx=pd.date_range(a,b,freq='1h',tz='UTC'); pnl=np.zeros(len(idx))
    for o in D.itertuples():
        c=closes(o.pair); seg=c.loc[o.entry_t:o.exit_t]
        if len(seg)<1: continue
        m=seg.values/seg.values[0]-1; m[-1]=o.ret
        tt=seg.index; ii=idx.searchsorted(tt)
        ok=ii<len(idx); ii=ii[ok]; v=(o.stake*m)[ok]
        # unrealized during, realized after exit
        if len(ii)==0: continue
        add=np.zeros(len(idx)); add[ii]=v
        add[ii[-1]:]=v[-1]
        pnl+=add
    eq=wallet+pnl; pk=np.maximum.accumulate(eq); return pd.Series(eq,idx),((pk-eq)/pk).max()
def boot(eq,years=1.0,n=4000,blk=14,seed=0):
    d=eq.resample('1D').last().pct_change().dropna().values; rng=np.random.default_rng(seed); L=int(365*years)
    nb=L//blk+1; ends=[];ruin=[];dd50=[]
    for _ in range(n):
        st=rng.integers(0,len(d)-blk,nb); path=np.concatenate([d[s:s+blk] for s in st])[:L]
        e=np.cumprod(1+path); pk=np.maximum.accumulate(np.r_[1,e]); dd=((pk-np.r_[1,e])/pk).max()
        ends.append(e[-1]); dd50.append(dd>=0.5); ruin.append(e.min()<=0.2)
    ends=np.array(ends); return dict(b_med=np.median(ends),b_p05=np.percentile(ends,5),b_ploss=(ends<1).mean(),b_pdd50=np.mean(dd50),b_pruin80=np.mean(ruin))
AUD=lambda T: T.sort_values(['pair','entry_t']).sort_values('entry_t')   # == audit.py ordering (reproduces 376/+$539.05, 512/+$331.48)
def RND(seed): return lambda T: T.sample(frac=1,random_state=seed).sort_values('entry_t',kind='stable')
def rdd(D,wallet=200.0):
    if not len(D): return 0.0
    D=D.sort_values('exit_t'); eq=wallet+np.r_[0,np.cumsum(D.stake*D.ret)]; return float(((np.maximum.accumulate(eq)-eq)/np.maximum.accumulate(eq)).max())
if __name__=='__main__':
    rows=[]
    files={'d4_q95':'res/trades_b1_d4_tp5_sl0_h48_q0.95.csv','d4_q93':'res/trades_b1_d4_tp5_sl0_h48_q0.93.csv','d4_q97':'res/trades_b1_d4_tp5_sl0_h48_q0.97.csv','d3_q97':'res/trades_b1_d3_tp5_sl0_h48_q0.97.csv'}
    schemes=[('fixed',3,None),('fixed',5,None)]+[('comp',s,None) for s in (1,2,3,4,5,8)]+[('comp',3,0.25),('comp',5,0.25),('comp',5,0.15),('comp',3,0.15),('comp',8,0.15)]
    for nm,fn in files.items():
        T=pd.read_csv(fn,parse_dates=['entry_t','exit_t'])
        for fold,a,b in (('y2',T1,T2),('y3',T2,TE)):
            S=T[(T.entry_t>=a)&(T.entry_t<b)]
            for mode,sl,f in schemes:
                D,end=sim(S,sl,f,mode=mode,order=AUD)
                rs=[sim(S,sl,f,mode=mode,order=RND(k))[1] for k in range(30)]
                eq,dd=mtm(D,200.0,a,b+pd.Timedelta('3D'),mode)
                bo=boot(eq)
                rows.append(dict(rule=nm,fold=fold,mode=mode,slots=sl,f=f if f else (round(1/sl,3) if mode=='comp' else None),n=len(D),win=(D.ret>0).mean(),
                    end=end,ret=end/200-1,end_rnd_p10=np.percentile(rs,10),end_rnd_med=np.median(rs),end_rnd_p90=np.percentile(rs,90),mdd_mtm=dd,min_eq=eq.min(),**bo))
                print({k:(round(v,3) if isinstance(v,float) else v) for k,v in rows[-1].items()},flush=True)
    pd.DataFrame(rows).to_csv('res/compound_premove.csv',index=False)
