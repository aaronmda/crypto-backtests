"""Features (closed-bar only, no lookahead) + forward labels for pre-move pattern study. 1h Coinbase candles (+ Binance taker flow when available)."""
import numpy as np, pandas as pd, json, os, glob
D=os.path.dirname(os.path.abspath(__file__))
HOLD_START=pd.Timestamp('2025-11-25',tz='UTC')
def load(pair,src='d1h'):
    df=pd.read_csv(f"{D}/{src}/{pair}.csv",parse_dates=['time']).set_index('time').sort_index()
    idx=pd.date_range(df.index[0],df.index[-1],freq='1h')
    df=df.reindex(idx); df['volume']=df.volume.fillna(0); c=df.close.ffill()
    for k in ('open','high','low'): df[k]=df[k].fillna(c)
    df['close']=c; df.index.name='time'; return df
def rsi(c,n=14):
    d=c.diff(); u=d.clip(lower=0).ewm(alpha=1/n,adjust=False).mean(); v=(-d.clip(upper=0)).ewm(alpha=1/n,adjust=False).mean(); return 100-100/(1+u/(v+1e-12))
def feats(df,btc,mkt,bn=None):
    o,h,l,c,v=df.open,df.high,df.low,df.close,df.volume; F=pd.DataFrame(index=df.index); dv=v*c
    for n in (1,2,4,12,24,72,168): F[f'r{n}']=c/c.shift(n)-1
    med=dv.rolling(168,min_periods=48).median()+1e-9
    F['vs1']=dv/med; F['vs4']=dv.rolling(4).mean()/med; F['vs24']=dv.rolling(24).mean()/(dv.rolling(720,min_periods=200).median()+1e-9)
    F['vacc']=dv.rolling(4).mean()/(dv.rolling(24).mean()+1e-9)
    F['vtrend']=dv.rolling(24).mean()/(dv.rolling(168).mean()+1e-9)
    F['dvlog']=np.log10(dv.rolling(168,min_periods=48).mean()+1)
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    atr14=tr.rolling(14).mean(); atr100=tr.rolling(100).mean(); F['atrc']=atr14/(atr100+1e-12); F['atrp']=atr14/c
    m=c.rolling(20).mean(); sd=c.rolling(20).std(); bw=4*sd/m; F['bbw']=bw; F['bbw_pct']=bw.rolling(720,min_periods=200).rank(pct=True)
    F['bbpos']=(c-(m-2*sd))/(4*sd+1e-12)
    for n in (24,72,168,720): F[f'brk{n}']=c/h.shift(1).rolling(n,min_periods=n//2).max()-1
    F['dlow168']=c/l.rolling(168).min()-1
    F['rng24']=h.rolling(24).max()/l.rolling(24).min()-1
    F['rsi']=rsi(c); F['rsi_s']=rsi(c,6)
    F['clv']=((c-l)-(h-c))/(h-l+1e-12); F['uwick']=(h-np.maximum(o,c))/(h-l+1e-12)
    hl=(l>l.shift()).astype(int); F['hl_run']=hl.groupby((hl==0).cumsum()).cumsum()
    up=(c>o).astype(int); F['up_run']=up.groupby((up==0).cumsum()).cumsum()
    F['quiet24']=(c.pct_change().abs().rolling(24).max())
    b=btc.reindex(df.index).ffill()
    for n in (1,4,24): F[f'btc{n}']=b/b.shift(n)-1; F[f'rs{n}']=F[f'r{n}']-F[f'btc{n}']
    mk=mkt.reindex(df.index)
    for col in mk.columns: F[col]=mk[col]
    F['hour']=df.index.hour; F['dow']=df.index.dayofweek
    if bn is not None:
        bb=bn.reindex(df.index); tb=bb.tbv/(bb.v+1e-12)
        F['bn_tb1']=tb; F['bn_tb4']=bb.tbv.rolling(4).sum()/(bb.v.rolling(4).sum()+1e-12); F['bn_tb24']=bb.tbv.rolling(24).sum()/(bb.v.rolling(24).sum()+1e-12)
        F['bn_tbz']=(tb-tb.rolling(168,min_periods=48).mean())/(tb.rolling(168,min_periods=48).std()+1e-9)
        F['bn_n']=bb.n/(bb.n.rolling(168,min_periods=48).median()+1e-9)
        F['bn_vs']=bb.qv/(bb.qv.rolling(168,min_periods=48).median()+1e-9)
        F['bn_share']=bb.qv/(bb.qv+dv+1e-9)
        F['bn_r1']=bb.c/bb.c.shift(1)-1
        F['bn_lead']=F['bn_r1']-F['r1']
    F['age_h']=np.arange(len(df))
    return F
def labels(df,H=(1,4,12,24)):
    c,h,l=df.close,df.high,df.low; L=pd.DataFrame(index=df.index)
    for n in H:
        fh=h[::-1].rolling(n,min_periods=1).max()[::-1].shift(-1); fl=l[::-1].rolling(n,min_periods=1).min()[::-1].shift(-1)
        L[f'mfe{n}']=fh/c-1; L[f'mae{n}']=fl/c-1
    L['fwd24']=c.shift(-24)/c-1
    return L
