"""Day-4 experiment (2026-11-16): 15m-bar mean reversion with BTC regime filter.
Regime = BTC 15m close > EMA(800) on 15m (~EMA200 on 1h). Entry: close < BB(20,k) lower & RSI(14)<r, maker limit d below,
entry_timeout 4 bars. Same pessimistic engine.simulate fill rules. Per-pair independent sims at $30.77 each, summed.
Train = first 60% of bars, test = last 40%. Select on train only."""
import sys, itertools, pandas as pd, numpy as np
sys.path.insert(0,"./backtest")
from engine import load, ema, rsi, simulate, stats
PAIRS=["DOGE-USD","XLM-USD","BTC-USD","ETH-USD","SOL-USD","XRP-USD","AVAX-USD","LINK-USD","SUI-USD","ADA-USD"]
btc=load("BTC-USD",900); btc["up"]=btc.close>ema(btc.close,800)
D={}
for p in PAIRS:
    df=load(p,900).merge(btc[["time","up"]],on="time",how="left"); df["up"]=df.up.fillna(False).astype(bool)
    m=df.close.rolling(20).mean(); sd=df.close.rolling(20).std(); df["m"]=m; df["sd"]=sd; df["rsi"]=rsi(df.close); D[p]=df
rows=[]
for regime,r,k,d,tp,sl,hold in itertools.product([True,False],[15,20,25],[2.0,2.5,3.0],[0.0,0.005],[0.02,0.035],[0.04,0.08],[96,288]):
    agg={"tr":[], "te":[]}
    for p,df in D.items():
        n=len(df); cut=int(n*0.6)
        sig=((df.close<df.m-k*df.sd)&(df.rsi<r)&((df.up) if regime else True)).to_numpy().copy(); sig[:800]=False
        lim=(df.close*(1-d)).values
        agg["tr"].append(simulate(df,sig,lim,tp,sl,hold,i0=800,i1=cut))
        agg["te"].append(simulate(df,sig,lim,tp,sl,hold,i0=cut))
    tr=pd.concat(agg["tr"]); te=pd.concat(agg["te"])
    rows.append(dict(regime=regime,r=r,k=k,d=d,tp=tp,sl=sl,hold=hold,tr_n=len(tr),tr_tot=round(tr.pnl.sum(),2) if len(tr) else 0,
        tr_win=round((tr.pnl>0).mean()*100,1) if len(tr) else np.nan,te_n=len(te),te_tot=round(te.pnl.sum(),2) if len(te) else 0,
        te_win=round((te.pnl>0).mean()*100,1) if len(te) else np.nan,te_avg=round(te.pnl.mean(),3) if len(te) else np.nan))
df=pd.DataFrame(rows); df.to_csv("backtest/exp_d4_15m.csv",index=False)
b=D["BTC-USD"]; cut=int(len(b)*0.6)
print(f"train {b.time.iloc[800].date()}..{b.time.iloc[cut-1].date()} test {b.time.iloc[cut].date()}..{b.time.iloc[-1].date()}")
for reg in (True,False):
    s=df[df.regime==reg]
    print(f"\nregime={reg}: configs={len(s)} train>0 {(s.tr_tot>0).mean():.2f} test>0 {(s.te_tot>0).mean():.2f} median test ${s.te_tot.median():.2f}")
    print(s.sort_values("tr_tot",ascending=False).head(8).to_string(index=False))
