"""Indicators implemented exactly as in the backtest (pandas ewm, Wilder RSI, sample std BB)."""
import numpy as np
import pandas as pd

def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()

def rsi(c: pd.Series, n: int = 14) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)

def bollinger_lower(c: pd.Series, n: int, k: float) -> pd.Series:
    return c.rolling(n).mean() - k * c.rolling(n).std()
