import sys, numpy as np, pandas as pd, itertools, json
from multiprocessing import Pool
sys.path.insert(0,"./backtest")
from engine import *; from strategies import *
PAIRS=["DOGE-USD","XLM-USD","BTC-USD","ETH-USD","SOL-USD","XRP-USD","AVAX-USD","LINK-USD","SUI-USD","ADA-USD"]
STRATS=["mr_bb","ema_pb","breakout","range","random"]
SPLIT=0.6
def job(args):
    pair,g = args
    df = load(pair,g)
    # use the last 365 days for both timeframes so splits align in time
    df = df[df.time >= df.time.max()-pd.Timedelta(days=365)].reset_index(drop=True)
    f = features(df); n=len(df); cut=int(n*SPLIT); rows=[]
    for s in STRATS:
        for pi,p in enumerate(grid(s)):
            sig,lim,mode = signals(s,df,f,p)
            for part,(a,b) in (("train",(200,cut)),("test",(cut,n))):
                t = simulate(df,sig,lim,p["tp"],p["sl"],p["hold"],entry_mode=mode,i0=a,i1=b)
                st = stats(t); rows.append(dict(pair=pair,g=g,strat=s,pid=pi,params=json.dumps(p),part=part,**st))
    return rows
if __name__=="__main__":
    jobs=list(itertools.product(PAIRS,[900,3600]))
    with Pool(7) as pool: res = pool.map(job, jobs)
    out = pd.DataFrame([r for rr in res for r in rr]); out.to_csv("./backtest/grid_results.csv",index=False)
    print(len(out))
