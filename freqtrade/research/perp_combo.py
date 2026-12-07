"""BACKTEST ONLY. Perp L/S multi-strategy book: union of the per-family train winners (chosen on Y1+Y2 only, no Y3 look) sharing one
$200 wallet, so the bot trades more days. Same costs as perp_sweep.py (0.10%+0.03%/side, 20%/yr funding cost on every open hour)."""
import sys,json,pandas as pd
sys.path.insert(0,'lib'); from eng import portfolio
import perp_sweep as ps
from strats import F
from cands import inv
def trs(tf,fam,prm,tag):
    g,f=F[fam]; out={}
    for p in ps.PAIRS:
        df=ps.D[tf][p]; b=ps.D[tf]['BTC-USD']
        for s in 'LS':
            d2,b2=(df,b) if s=='L' else (inv(df),inv(b)); ent,ext,kw=f(d2,b2,**prm); kw=dict(kw); kw.update(mk=0.001,tk=0.001,slip=0.0003)
            t=ps.run_pair(d2,ent.fillna(False).values,ext.fillna(False).values,**kw)
            if len(t): t['ret']=t['ret']-(t.exit_t-t.entry_t).dt.total_seconds()/3600*ps.FUND
            out[f'{tag}|{p}{s}']=t
    return out
R=pd.read_csv('results/perp_sweep_nov27.csv'); R=R[(R.tf!='15m')&(R.slots==3)&(R.Y1_net>0)&(R.Y2_net>0)].copy()
R['trmin']=R[['Y1_net','Y2_net']].min(axis=1); best=R.sort_values('trmin',ascending=False).groupby(['tf','fam']).head(1)
print(best[['tf','fam','params','Y1_net','Y2_net']].to_string(index=False))
ALL={}
for r in best.itertuples(): ALL.update(trs(r.tf,r.fam,json.loads(r.params),f'{r.tf}_{r.fam}'))
def ev(keys,S,label):
    tr={k:v for k,v in ALL.items() if k.split('|')[0] in keys}; row=dict(book=label,slots=S)
    for w,(a,b) in ps.WINY.items():
        r,_=portfolio(tr,200,S,a,b); row.update({w+'_net':round(r['net'],2),w+'_n':r['trades'],w+'_days':round(r['days_with_trade']*100),w+'_mdd':round(r['mdd']*100,1)})
    return row
tags=[f'{r.tf}_{r.fam}' for r in best.itertuples()]
rows=[]
# books built ONLY from train ranking: top-k families by train min
for k in (2,3,4,5,len(tags)):
    for S in (3,5,8): rows.append(ev(tags[:k],S,'top%d:'%k+'+'.join(tags[:k])))
pd.set_option('display.width',300); pd.set_option('display.max_colwidth',90)
X=pd.DataFrame(rows); print(X.to_string(index=False)); X.to_csv('results/perp_combo_nov27.csv',index=False)
