"""Day-6 experiment (2026-11-18): slow daily-bar trend following (fewer, bigger moves so fees matter less).
Daily bars resampled from 6h data (~3y). Signals: 'brk' close > prior N-day high (N 20/55); 'cross' EMA20 crosses above EMA50.
Optional BTC regime: BTC daily close > EMA50. Entry: post-only maker limit at close*(1-d), d in {0,1%}, wait 2 bars.
Exits per engine.simulate (maker TP, taker SL/time with 0.1% slip). Per-pair at $30.77, summed. Train 60% / test 40%."""
import sys, itertools, numpy as np, pandas as pd
sys.path.insert(0,"./backtest")
from engine import load, simulate, ema
PAIRS=["DOGE-USD","XLM-USD","BTC-USD","ETH-USD","SOL-USD","XRP-USD","AVAX-USD","LINK-USD","SUI-USD","ADA-USD"]
def daily(p):
    d=load(p,21600).set_index("time").resample("1D").agg(dict(open="first",high="max",low="min",close="last")).dropna()
    return d.reset_index()
D={p:daily(p) for p in PAIRS}
btc=D["BTC-USD"].set_index("time"); breg=btc.close>ema(btc.close,50)
rows=[]; W0=60
for kind,N,regon,d,tp,sl,hold in itertools.product(["brk","cross"],[20,55],[True,False],[0.0,0.01],[0.08,0.15,0.25],[0.06,0.12],[10,30]):
    if kind=="cross" and N==55: continue
    TR,TE=[],[]
    for p,df in D.items():
        reg=breg.reindex(df.time).fillna(False).values.astype(bool) if regon else np.ones(len(df),bool)
        if kind=="brk": s=(df.close>df.high.rolling(N).max().shift(1)).values
        else:
            f,sl_=ema(df.close,20),ema(df.close,50); s=((f>sl_)&(f.shift(1)<=sl_.shift(1))).values
        sig=np.nan_to_num(s&reg).astype(bool); sig[:W0]=False
        lim=(df.close*(1-d)).values; n=len(df); cut=int(n*0.6)
        TR.append(simulate(df,sig,lim,tp,sl,hold,entry_timeout=2,i0=W0,i1=cut))
        TE.append(simulate(df,sig,lim,tp,sl,hold,entry_timeout=2,i0=cut,i1=n))
    tr=pd.concat(TR); te=pd.concat(TE)
    f=lambda t,c:(round(c(t),3) if len(t) else np.nan)
    rows.append(dict(kind=kind,N=N,reg=regon,d=d,tp=tp,sl=sl,hold=hold,tr_n=len(tr),tr_tot=f(tr,lambda t:t.pnl.sum()),
        tr_win=f(tr,lambda t:(t.pnl>0).mean()*100),te_n=len(te),te_tot=f(te,lambda t:t.pnl.sum()),
        te_win=f(te,lambda t:(t.pnl>0).mean()*100),te_avg=f(te,lambda t:t.pnl.mean())))
b=D["BTC-USD"]; cut=int(len(b)*0.6)
print(f"train {b.time.iloc[W0].date()}..{b.time.iloc[cut-1].date()} test {b.time.iloc[cut].date()}..{b.time.iloc[-1].date()}")
print("BTC test-period buy&hold %:", round((b.close.iloc[-1]/b.close.iloc[cut]-1)*100,1))
df=pd.DataFrame(rows).fillna({"tr_tot":0,"te_tot":0}); df.to_csv("backtest/exp_d6_daily.csv",index=False)
for k in ("brk","cross"):
  for r in (True,False):
    s=df[(df.kind==k)&(df.reg==r)]
    print(f"\n{k} reg={r}: n={len(s)} train>0 {(s.tr_tot>0).mean():.2f} test>0 {(s.te_tot>0).mean():.2f} both>0 {((s.tr_tot>0)&(s.te_tot>0)).mean():.2f} median test ${s.te_tot.median():.2f}")
    print(s.sort_values("tr_tot",ascending=False).head(4).to_string(index=False))
