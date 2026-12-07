"""Day-2 experiment (2026-11-14): does dropping the BTC>EMA200 regime filter work if entries are
made much stricter (capitulation only)? Same pessimistic fill rules as portfolio.py. Select on TRAIN only."""
import sys, itertools, pandas as pd
sys.path.insert(0,"./backtest")
from portfolio import build, run
from engine import stats
T,btcup,D=build(); n=len(T); cut=int(n*0.6)
rows=[]
for regime,r,k,tp,sl in itertools.product([True,False],[15,20,25],[2.0,2.5,3.0],[0.025,0.035,0.05],[0.05,0.08,0.12]):
    p=dict(r=r,k=k,d=0.005,tp=tp,sl=sl,hold=72,regime=regime)
    tr=stats(run(T,btcup,D,a=200,b=cut,**p)); te=stats(run(T,btcup,D,a=cut,b=n,**p))
    rows.append(dict(regime=regime,r=r,k=k,tp=tp,sl=sl,tr_n=tr['trades'],tr_tot=tr['total'],tr_win=tr['win'],tr_mdd=tr['mdd'],
                     te_n=te['trades'],te_tot=te['total'],te_win=te['win'],te_avg=te['avg'],te_mdd=te['mdd']))
df=pd.DataFrame(rows); df.to_csv("exp_d2_noregime.csv",index=False)
print(f"train {T[200].date()}..{T[cut-1].date()}  test {T[cut].date()}..{T[n-1].date()}")
for reg in (True,False):
    s=df[df.regime==reg]
    print(f"\nregime={reg}: configs={len(s)} train>0: {(s.tr_tot>0).mean():.2f} test>0: {(s.te_tot>0).mean():.2f}  median test total ${s.te_tot.median():.2f}")
    print(s.sort_values("tr_tot",ascending=False).head(8).to_string(index=False))
