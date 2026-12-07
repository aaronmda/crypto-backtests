#!/usr/bin/env python3
"""Import the existing Coinbase CSVs from ./data into Freqtrade's feather store
so backtests use the same candles as trading/EXPERIMENTS.md. Does not modify those CSVs."""
from pathlib import Path
import pandas as pd
from freqtrade.data.history import get_datahandler
from freqtrade.enums import CandleType

SRC = Path("./data")
DATADIR = Path("user_data/data/coinbase")
PAIRS = [
    "DOGE/USD", "XLM/USD", "BTC/USD", "ETH/USD", "SOL/USD",
    "XRP/USD", "AVAX/USD", "LINK/USD", "SUI/USD", "ADA/USD",
]
GRAN = {3600: "1h", 21600: "6h"}


def main():
    DATADIR.mkdir(parents=True, exist_ok=True)
    dh = get_datahandler(DATADIR, data_format="feather")
    for g, tf in GRAN.items():
        for pair in PAIRS:
            src = SRC / f"{pair.replace('/', '-')}_{g}.csv"
            if not src.exists():
                print(f"MISSING {src}")
                continue
            raw = pd.read_csv(src, parse_dates=["time"])
            df = pd.DataFrame({
                "date": pd.to_datetime(raw["time"], utc=True),
                "open": raw["open"].astype(float),
                "high": raw["high"].astype(float),
                "low": raw["low"].astype(float),
                "close": raw["close"].astype(float),
                "volume": raw["volume"].astype(float),
            }).sort_values("date").drop_duplicates("date").reset_index(drop=True)
            dh.ohlcv_store(pair, tf, df, CandleType.SPOT)
            print(f"stored {pair} {tf}: n={len(df)} {df.date.iloc[0]} -> {df.date.iloc[-1]}")


if __name__ == "__main__":
    main()
