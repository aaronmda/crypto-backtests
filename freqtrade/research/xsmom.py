"""BACKTEST ONLY. Cross-sectional momentum / top-mover rotation (daily close-to-close, decided on closed bar, traded at next bar's open approx = close).
Spot: long top-k of the 49-pair universe by N-bar return, BTC>EMA(regime) filter optional, hysteresis: keep a holding while it stays in top M.
   cost per side: taker 0.9% + 0.2% slip ('taker') or maker 0.5% ('maker', optimistic: assumes post-only fills at close).
Perp (11 majors): long top-k / short bottom-k, 0.13%/side, funding cost 20%/yr on gross notional.
Equal weight, $200. Folds Y1/Y2 train, Y3 held-out."""
import os,json,numpy as np,pandas as pd,itertools
EX={'MOG-USD','PAXG-USD','KEYCAT-USD','PEARL-USD','AUDD-USDC','EURC-USDC','TGBP-USDC','USDC-EUR','USDT-USDC','XSGD-USDC'}
PAIRS=sorted(f[:-9] for f in os.listdir('data') if f.endswith('_3600.csv') and f[:-9] not in EX)
MAJ="BTC-USD ETH-USD SOL-USD XRP-USD DOGE-USD ADA-USD LINK-USD AVAX-USD SUI-USD XLM-USD LTC-USD".split()
def closes(rule):
    S={}
    for p in PAIRS:
        d=pd.read_csv(f'data/{p}_3600.csv',parse_dates=['time']).set_index('time').close
        S[p]=d.resample(rule).last()
    return pd.DataFrame(S)
T=lambda s: pd.Timestamp(s,tz='UTC')
W={'Y1':(T('2023-11-22'),T('2024-11-22')),'Y2':(T('2024-11-22'),T('2025-11-22')),'Y3':(T('2025-11-22'),T('2026-11-25'))}
def run(C,univ,N,k,M,regime,cost,ls,fund):
    C=C[univ]; R=C.pct_change(); mom=C/C.shift(N)-1
    btc=C['BTC-USD'] if 'BTC-USD' in C else None; reg=(btc>btc.ewm(span=50,adjust=False).mean()) if regime else pd.Series(True,index=C.index)
    hold_l=set(); hold_s=set(); eq=[]; e=1.0; turn=0; days=[]
    idx=C.index
    for t in range(N+1,len(idx)-1):
        m=mom.iloc[t].dropna()
        if len(m)<2*k+1: eq.append((idx[t+1],e)); continue
        rk=m.rank(ascending=False)
        if reg.iloc[t] or ls:
            keep={p for p in hold_l if p in rk and rk[p]<=M}; new=[p for p in rk.sort_values().index if p not in keep][:max(0,k-len(keep))]; nl=keep|set(new)
        else: nl=set()
        if ls:
            rs=m.rank(); keep={p for p in hold_s if p in rs and rs[p]<=M}; new=[p for p in rs.sort_values().index if p not in keep and p not in nl][:max(0,k-len(keep))]; ns=keep|set(new)
        else: ns=set()
        ch=len(nl^hold_l)+len(ns^hold_s); 
        if ch: days.append(idx[t].floor('D'))
        nslot=k*(2 if ls else 1)
        e*=1-cost*ch/nslot; turn+=ch
        r1=R.iloc[t+1]; pr=0.0
        for p in nl: pr+=np.nan_to_num(r1.get(p,0))/nslot
        for p in ns: pr+=(1/(1+np.nan_to_num(r1.get(p,0)))-1)/nslot
        pr-=fund*(len(nl)+len(ns))/nslot*((idx[1]-idx[0]).total_seconds()/3600)
        e*=1+pr; hold_l,hold_s=nl,ns; eq.append((idx[t+1],e))
    E=pd.Series(dict(eq)); D=pd.Series(1,index=pd.DatetimeIndex(days)) if days else pd.Series(dtype=float)
    out={}
    for w,(a,b) in W.items():
        s=E[(E.index>=a)&(E.index<b)]
        if len(s)<10: out[w+'_net']=None; continue
        out[w+'_net']=round(200*(s.iloc[-1]/s.iloc[0]-1),2); out[w+'_mdd']=round(100*(1-s/s.cummax()).max(),1)
        dd=D[(D.index>=a)&(D.index<b)]; out[w+'_days']=round(100*dd.index.nunique()/((b-a).days),0)
    return out
rows=[]
for rule in ('1D','4h'):
    C=closes(rule)
    for N,k,M,reg,cm in itertools.product((3,7,14,30) if rule=='1D' else (6,18,42),(1,3,5),(1,2),(0,1),('taker','maker')):
        M2=k*M; cost=0.011 if cm=='taker' else 0.005
        rows.append(dict(kind='spot',rule=rule,N=N,k=k,M=M2,regime=reg,cost=cm,**run(C,PAIRS,N,k,M2,reg,cost,False,0)))
    for N,k,M in itertools.product((3,7,14,30) if rule=='1D' else (6,18,42),(1,2,3),(1,2)):
        rows.append(dict(kind='perpLS',rule=rule,N=N,k=k,M=k*M,regime=0,cost='0.13%',**run(C,MAJ,N,k,k*M,0,0.0013,True,0.20/8760)))
R=pd.DataFrame(rows); R.to_csv('results/xsmom_nov27.csv',index=False)
R['trmin']=R[['Y1_net','Y2_net']].min(axis=1); pd.set_option('display.width',250)
for kd in ('spot','perpLS'):
    X=R[R.kind==kd].sort_values('trmin',ascending=False); print(kd,'train-pos',((X.Y1_net>0)&(X.Y2_net>0)).sum(),'of',len(X)); print(X.head(12).to_string(index=False))
