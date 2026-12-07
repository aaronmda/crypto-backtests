import requests, time, sys, os, pandas as pd, json
from datetime import datetime, timezone, timedelta
BASE="https://api.exchange.coinbase.com"
PAIRS=sys.argv[1].split(",") if len(sys.argv)>1 else ["DOGE-USD","XLM-USD","BTC-USD","ETH-USD","SOL-USD","XRP-USD","AVAX-USD","LINK-USD","SUI-USD","ADA-USD"]
GRANS={int(x.split(":")[0]):int(x.split(":")[1]) for x in (sys.argv[2] if len(sys.argv)>2 else "900:365,3600:400").split(",")}
S=requests.Session()
meta={}
for p in PAIRS:
    meta[p]=S.get(f"{BASE}/products/{p}",timeout=20).json()
    for g,days in GRANS.items():
        out=f"data/{p}_{g}.csv"
        if os.path.exists(out): continue
        end=datetime.now(timezone.utc).replace(second=0,microsecond=0)
        start_all=end-timedelta(days=days); rows=[]
        cur=end
        while cur>start_all:
            st=max(start_all,cur-timedelta(seconds=g*300))
            for attempt in range(6):
                r=S.get(f"{BASE}/products/{p}/candles",params={"granularity":g,"start":st.isoformat(),"end":cur.isoformat()},timeout=30)
                if r.status_code==200: break
                time.sleep(1+attempt)
            d=r.json() if r.status_code==200 else []
            rows+=d; cur=st; time.sleep(0.15)
        df=pd.DataFrame(rows,columns=["time","low","high","open","close","volume"]).drop_duplicates("time").sort_values("time")
        df["time"]=pd.to_datetime(df["time"],unit="s",utc=True)
        df.to_csv(out,index=False); print(p,g,len(df),df.time.min(),df.time.max(),flush=True)
json.dump(meta,open("data/products.json","w"),indent=1)
