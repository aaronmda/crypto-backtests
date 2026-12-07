"""Day-3 experiment (2026-11-15): 6h bars, ~3 years of data (more trades than 1h/365d).
Family A: mean reversion  (BB(20,k) lower-band close + RSI(14)<r, maker limit -0.5%, BTC 6h close > EMA(e) regime).
Family B: trend breakout  (close > prior 20-bar high, BTC regime, taker entry next open).
Each pair simulated independently with $30.77 per trade (engine.simulate, same pessimistic fill rules).
Train = first 60% of bars, test = last 40%. Selection on train only."""
import sys, itertools, numpy as np, pandas as pd
sys.path.insert(0,"./backtest")
from engine import load, simulate, stats, ema, rsi
PAIRS=["DOGE-USD","XLM-USD","BTC-USD","ETH-USD","SOL-USD","XRP-USD","AVAX-USD","LINK-USD","SUI-USD","ADA-USD"]
btc=load("BTC-USD",21600).set_index("time")
D={p:load(p,21600) for p in PAIRS}
def agg(tlist):
    t=pd.concat(tlist) if tlist else pd.DataFrame(columns=["pnl"])
    if len(t)==0: return 0,np.nan,0.0,np.nan
    return len(t), round((t.pnl>0).mean()*100,1), round(t.pnl.sum(),2), round(t.pnl.mean(),3)
rows=[]
for fam in ("A","B"):
    grid = itertools.product([50,200],[2.0,2.5],[25,30],[0.04,0.06,0.10],[0.06,0.10],[12,28]) if fam=="A" else \
           itertools.product([50,200],[20,40],[0],[0.06,0.10,0.15],[0.04,0.06,0.10],[20,40])
    for e,k,r,tp,sl,hold in grid:
        TR,TE=[],[]
        for p,df in D.items():
            b=btc.close.reindex(df.time); reg=(b>ema(btc.close,e).reindex(df.time)).values
            c=df.close
            if fam=="A":
                m=c.rolling(20).mean(); sd=c.rolling(20).std(); sig=((c<m-k*sd)&(rsi(c)<r)).values&reg
                lim=(c*0.995).values; mode="maker"
            else:
                hh=df.high.rolling(int(k)).max().shift(1); sig=(c>hh).values&reg; lim=c.values; mode="taker"
            sig=np.nan_to_num(sig).astype(bool); n=len(df); cut=int(n*0.6)
            TR.append(simulate(df,sig,lim,tp,sl,hold,entry_mode=mode,i0=200,i1=cut))
            TE.append(simulate(df,sig,lim,tp,sl,hold,entry_mode=mode,i0=cut,i1=n))
        a=agg(TR); b=agg(TE)
        rows.append(dict(fam=fam,ema=e,k=k,r=r,tp=tp,sl=sl,hold=hold,tr_n=a[0],tr_win=a[1],tr_tot=a[2],tr_avg=a[3],te_n=b[0],te_win=b[1],te_tot=b[2],te_avg=b[3]))
df=pd.DataFrame(rows); df.to_csv("exp_d3_6h.csv",index=False)
c0=D["BTC-USD"]; cut=int(len(c0)*0.6)
print(f"train {c0.time[200].date()}..{c0.time[cut-1].date()}  test {c0.time[cut].date()}..{c0.time.iloc[-1].date()}")
for f in ("A","B"):
    s=df[df.fam==f]
    print(f"\nfam {f}: configs={len(s)} train>0 {(s.tr_tot>0).mean():.2f} test>0 {(s.te_tot>0).mean():.2f} median test total ${s.te_tot.median():.2f}")
    print(s.sort_values("tr_tot",ascending=False).head(8).to_string(index=False))
