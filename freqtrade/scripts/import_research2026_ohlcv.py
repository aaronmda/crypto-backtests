#!/usr/bin/env python3
"""Import the research workdir*_3600.csv (public Coinbase candles, downloaded 2026-11-25) into a SEPARATE
Freqtrade datadir user_data/data/coinbase_research (does not touch the paper bots' datadir)."""
import sys
from pathlib import Path
import pandas as pd
from freqtrade.data.history import get_datahandler
from freqtrade.enums import CandleType
SRC=Path("research_data")  # folder of downloaded *_3600.csv candles; DATADIR=Path("user_data/data/coinbase_research")
def main(pairs):
    DATADIR.mkdir(parents=True,exist_ok=True); dh=get_datahandler(DATADIR,data_format="feather")
    for pair in pairs:
        src=SRC/f"{pair.replace('/','-')}_3600.csv"
        if not src.exists(): print("MISSING",src); continue
        raw=pd.read_csv(src,parse_dates=["time"])
        df=pd.DataFrame({"date":pd.to_datetime(raw.time,utc=True),"open":raw.open.astype(float),"high":raw.high.astype(float),
            "low":raw.low.astype(float),"close":raw.close.astype(float),"volume":raw.volume.astype(float)}).sort_values("date").drop_duplicates("date").reset_index(drop=True)
        dh.ohlcv_store(pair,"1h",df,CandleType.SPOT); print("stored",pair,len(df),df.date.iloc[0],df.date.iloc[-1])
if __name__=="__main__":
    main(sys.argv[1:] or ["BTC/USD","ETH/USD","SOL/USD","XRP/USD","DOGE/USD","ADA/USD","LINK/USD","AVAX/USD","SUI/USD","XLM/USD","LTC/USD"])
