"""Day-5 experiment (2026-11-17): maker-only pullback entry after a breakout.
Signal: close > prior N-bar high AND BTC close > EMA(e) on same timeframe. Entry: post-only maker limit at
retest level = max(prior N-bar high, close*(1-d)) ... specifically L = breakout level (prior N high) * (1 - d),
waiting up to W bars for a fill (trade-through only). Exits as engine.simulate (maker TP, taker SL/time stop).
Timeframes 1h (~1y) and 6h (~3y). Per-pair independent sims at $30.77, summed. Train first 60% / test last 40%."""
import sys, itertools, numpy as np, pandas as pd
sys.path.insert(0,"./backtest")
from engine import load, simulate, ema
PAIRS=["DOGE-USD","XLM-USD","BTC-USD","ETH-USD","SOL-USD","XRP-USD","AVAX-USD","LINK-USD","SUI-USD","ADA-USD"]
rows=[]
for g,e in ((3600,200),(21600,50)):
    btc=load("BTC-USD",g).set_index("time"); breg=btc.close>ema(btc.close,e)
    D={p:load(p,g) for p in PAIRS}
    for N,d,W,tp,sl,hold in itertools.product([20,48],[0.0,0.005,0.01],[6,12],[0.02,0.035,0.06],[0.04,0.08],[24,72]):
        TR,TE=[],[]
        for p,df in D.items():
            reg=breg.reindex(df.time).fillna(False).values.astype(bool)
            hh=df.high.rolling(N).max().shift(1)
            sig=np.nan_to_num((df.close>hh).values&reg).astype(bool); sig[:max(e,N)+1]=False
            lim=(hh*(1-d)).values
            n=len(df); cut=int(n*0.6)
            TR.append(simulate(df,sig,lim,tp,sl,hold,entry_timeout=W,i0=e,i1=cut))
            TE.append(simulate(df,sig,lim,tp,sl,hold,entry_timeout=W,i0=cut,i1=n))
        tr=pd.concat(TR); te=pd.concat(TE)
        f=lambda t,c: (round(c(t),3) if len(t) else np.nan)
        rows.append(dict(tf=g//3600,N=N,d=d,W=W,tp=tp,sl=sl,hold=hold,tr_n=len(tr),tr_tot=f(tr,lambda t:t.pnl.sum()),
            tr_win=f(tr,lambda t:(t.pnl>0).mean()*100),te_n=len(te),te_tot=f(te,lambda t:t.pnl.sum()),
            te_win=f(te,lambda t:(t.pnl>0).mean()*100),te_avg=f(te,lambda t:t.pnl.mean())))
    b=D["BTC-USD"]; cut=int(len(b)*0.6)
    print(f"tf={g//3600}h train {b.time.iloc[e].date()}..{b.time.iloc[cut-1].date()} test {b.time.iloc[cut].date()}..{b.time.iloc[-1].date()}")
df=pd.DataFrame(rows).fillna({"tr_tot":0,"te_tot":0}); df.to_csv("backtest/exp_d5_pullback.csv",index=False)
for tf in (1,6):
    s=df[df.tf==tf]
    print(f"\n{tf}h: configs={len(s)} train>0 {(s.tr_tot>0).mean():.2f} test>0 {(s.te_tot>0).mean():.2f} median test ${s.te_tot.median():.2f} both>0 {((s.tr_tot>0)&(s.te_tot>0)).mean():.2f}")
    print(s.sort_values("tr_tot",ascending=False).head(8).to_string(index=False))
