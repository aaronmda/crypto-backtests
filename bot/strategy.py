"""Signal logic. Pure functions over closed-bar DataFrames (columns: time, open, high, low, close, volume)."""
from dataclasses import dataclass
from typing import Optional
import numpy as np
import pandas as pd
from indicators import ema, rsi, bollinger_lower

@dataclass
class Signal:
    product_id: str
    bar_time: pd.Timestamp
    close: float
    rsi: float
    lower_band: float
    limit_price: float

def regime_ok(btc: pd.DataFrame) -> bool:
    if len(btc) < 220:
        return False
    e = ema(btc.close, 200)
    return bool(btc.close.iloc[-1] > e.iloc[-1])

def pair_signal(pid: str, df: pd.DataFrame, cfg) -> Optional[Signal]:
    if len(df) < max(cfg.bb_len, cfg.rsi_len) + 30:
        return None
    lb = bollinger_lower(df.close, cfg.bb_len, cfg.bb_k)
    r = rsi(df.close, cfg.rsi_len)
    c = float(df.close.iloc[-1])
    if c < lb.iloc[-1] and r.iloc[-1] < cfg.rsi_max:
        return Signal(pid, df.time.iloc[-1], c, float(r.iloc[-1]), float(lb.iloc[-1]), c * (1 - cfg.entry_discount))
    return None

def best_signal(candles: dict, btc: pd.DataFrame, cfg) -> Optional[Signal]:
    """Mirror of the backtest: if BTC regime is up, among all oversold pairs pick the lowest RSI."""
    if not regime_ok(btc):
        return None
    sigs = [s for pid, df in candles.items() if (s := pair_signal(pid, df, cfg))]
    return min(sigs, key=lambda s: s.rsi) if sigs else None

def net_at_tp(notional: float, cfg) -> float:
    """Net $ if the maker take-profit fills, after maker fees on both legs."""
    return notional * cfg.take_profit - cfg.maker_fee * notional - cfg.maker_fee * notional * (1 + cfg.take_profit)
