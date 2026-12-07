"""Day-7 experiment (2026-11-19): relative-value mean reversion vs BTC (long-only).
Signal: z-score of log(alt/BTC) over L bars < -z (alt unusually cheap vs BTC), optional BTC regime (close>EMA200 / EMA50 on 6h).
Entry: post-only maker limit at close*(1-d), wait 4 bars. Exits: engine.simulate (maker TP, taker SL/time stop).
Timeframes 1h (~1y) and 6h (~3y). Alts only (BTC excluded). Per-pair sims at $30.77, summed. Train 60% / test 40%."""
import sys, itertools, numpy as np, pandas as pd
sys.path.insert(0,"./backtest")
from engine import load, simulate, ema
PAIRS=["DOGE-USD","XLM-USD","ETH-USD","SOL-USD","XRP-USD","AVAX-USD","LINK-USD","SUI-USD","ADA-USD"]
rows=[]
for g,e in ((3600,200),(21600,50)):
    btc=load("BTC-USD",g).set_index("time"); breg=btc.close>ema(btc.close,e)
    D={p:load(p,g) for p in PAIRS}
    for L,z,reg_on,d,tp,sl,hold in itertools.product([48,168],[2.0,2.5,3.0],[True,False],[0.0,0.005],[0.02,0.035,0.06],[0.04,0.08],[24,72]):
        TR,TE=[],[]
        for p,df in D.items():
            bc=btc.close.reindex(df.time).values
            lr=pd.Series(np.log(df.close.values/bc))
            zs=((lr-lr.rolling(L).mean())/lr.rolling(L).std()).values
            sig=np.nan_to_num(zs<-z).astype(bool)
            if reg_on: sig&=breg.reindex(df.time).fillna(False).values.astype(bool)
            i0=max(e,L)+1; sig[:i0]=False
            lim=(df.close*(1-d)).values; n=len(df); cut=int(n*0.6)
            TR.append(simulate(df,sig,lim,tp,sl,hold,entry_timeout=4,i0=i0,i1=cut))
            TE.append(simulate(df,sig,lim,tp,sl,hold,entry_timeout=4,i0=cut,i1=n))
        tr=pd.concat(TR); te=pd.concat(TE)
        f=lambda t,c: (round(c(t),3) if len(t) else np.nan)
        rows.append(dict(tf=g//3600,L=L,z=z,reg=reg_on,d=d,tp=tp,sl=sl,hold=hold,tr_n=len(tr),tr_tot=f(tr,lambda t:t.pnl.sum()),
            te_n=len(te),te_tot=f(te,lambda t:t.pnl.sum()),te_win=f(te,lambda t:(t.pnl>0).mean()*100),te_avg=f(te,lambda t:t.pnl.mean())))
    b=D["ETH-USD"]; cut=int(len(b)*0.6)
    print(f"tf={g//3600}h train {b.time.iloc[e].date()}..{b.time.iloc[cut-1].date()} test {b.time.iloc[cut].date()}..{b.time.iloc[-1].date()}")
df=pd.DataFrame(rows).fillna({"tr_tot":0,"te_tot":0}); df.to_csv("backtest/exp_d7_relative.csv",index=False)
for tf in (1,6):
  for r in (True,False):
    s=df[(df.tf==tf)&(df.reg==r)]
    print(f"\n{tf}h reg={r}: configs={len(s)} train>0 {(s.tr_tot>0).mean():.2f} test>0 {(s.te_tot>0).mean():.2f} median test ${s.te_tot.median():.2f} both>0 {((s.tr_tot>0)&(s.te_tot>0)).mean():.2f}")
    print(s.sort_values("tr_tot",ascending=False).head(4).to_string(index=False))
