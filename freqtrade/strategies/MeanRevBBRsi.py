# Port of ./bot/strategy.py for Freqtrade (separate program, GPL-3.0).
# Indicators match bot/indicators.py (pandas EMA, Wilder RSI, sample-std Bollinger).
# This is a paper/dry-run strategy; it does not place live orders by itself.
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

import pandas as pd
from pandas import DataFrame

from freqtrade.strategy import IStrategy, merge_informative_pair, stoploss_from_absolute


# Coinbase Intro tier (as of 2026-11-13). Freqtrade applies a single fee to both legs;
# configs set fee=0.009 (pessimistic taker). The $0.10 skip check still uses maker/maker
# on the intended take-profit path, matching the original bot.
MAKER_FEE = 0.005
TAKER_FEE = 0.009
ENTRY_DISCOUNT = 0.005
TAKE_PROFIT = 0.035
STOP_LOSS = 0.08
RSI_MAX = 25.0
BB_LEN = 20
BB_K = 2.0
RSI_LEN = 14
MAX_HOLD = timedelta(hours=72)
MIN_NET_PROFIT_USD = 0.10


def _ema(series: pd.Series, n: int) -> pd.Series:
    return series.ewm(span=n, adjust=False).mean()


def _wilder_rsi(close: pd.Series, n: int = 14) -> pd.Series:
    delta = close.diff()
    up = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    down = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / down
    return 100 - 100 / (1 + rs)


def _bollinger_lower(close: pd.Series, n: int, k: float) -> pd.Series:
    # pandas rolling std defaults to sample std (ddof=1), same as the original bot.
    return close.rolling(n).mean() - k * close.rolling(n).std()


def _net_at_tp(notional: float, tp: float = TAKE_PROFIT, fee: float = MAKER_FEE) -> float:
    # Same formula as bot/strategy.py net_at_tp: maker fee on both legs.
    return notional * tp - fee * notional - fee * notional * (1 + tp)


class MeanRevBBRsi(IStrategy):
    """1h BB(20,2) + RSI(14)<25, only when BTC 1h close > EMA200.

    Entry: limit 0.5% below close. Exit: +3.5% price TP, -8% price stop, 72h time stop.
    One position at a time is enforced by max_open_trades=1; if several pairs signal,
    confirm_trade_entry keeps the lowest-RSI name (same as the original bot).
    """

    INTERFACE_VERSION = 3
    timeframe = "1h"
    can_short = False
    startup_candle_count = 250
    process_only_new_candles = True
    use_exit_signal = False
    use_custom_stoploss = True
    ignore_roi_if_entry_signal = False
    position_adjustment_enable = False

    # Freqtrade's minimal_roi is after fees. 0.01654 is the after-fee profit at a
    # +3.5% price move when fee=0.009 (taker on both legs):
    # (1.035 * (1-0.009) - (1+0.009)) / (1+0.009) ≈ 0.016536.
    # This targets the same +3.5% price TP as the original bot, not 3.5% net.
    minimal_roi = {"0": 0.01654}

    # Fallback only. custom_stoploss pins the stop to 8% below the fill price.
    stoploss = -0.08
    trailing_stop = False

    order_types = {
        "entry": "limit",
        "exit": "limit",
        "stoploss": "market",
        "stoploss_on_exchange": False,
        "emergency_exit": "market",
        "force_exit": "market",
        "force_entry": "limit",
    }
    order_time_in_force = {"entry": "GTC", "exit": "GTC"}
    unfilledtimeout = {"entry": 240, "exit": 240, "exit_timeout_count": 0, "unit": "minutes"}

    def informative_pairs(self):
        return [("BTC/USD", self.timeframe)]

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["bb_lower"] = _bollinger_lower(dataframe["close"], BB_LEN, BB_K)
        dataframe["rsi"] = _wilder_rsi(dataframe["close"], RSI_LEN)

        informative = self.dp.get_pair_dataframe(pair="BTC/USD", timeframe=self.timeframe)
        informative = informative.copy()
        informative["btc_ema200"] = _ema(informative["close"], 200)
        dataframe = merge_informative_pair(
            dataframe, informative, self.timeframe, self.timeframe, ffill=True
        )
        btc_close = dataframe["close_1h"]
        btc_ema = dataframe["btc_ema200_1h"]
        dataframe["btc_regime"] = btc_close > btc_ema
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[
            (dataframe["close"] < dataframe["bb_lower"])
            & (dataframe["rsi"] < RSI_MAX)
            & (dataframe["btc_regime"] == True)  # noqa: E712
            & (dataframe["rsi"].notna())
            & (dataframe["bb_lower"].notna()),
            "enter_long",
        ] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        # Exits are ROI / stop / time-stop only.
        dataframe["exit_long"] = 0
        return dataframe

    def custom_entry_price(
        self,
        pair: str,
        trade,
        current_time: datetime,
        proposed_rate: float,
        entry_tag: Optional[str],
        side: str,
        **kwargs,
    ) -> float:
        return proposed_rate * (1.0 - ENTRY_DISCOUNT)

    def custom_stoploss(
        self,
        pair: str,
        trade,
        current_time: datetime,
        current_rate: float,
        current_profit: float,
        after_fill: bool,
        **kwargs,
    ) -> float:
        stop_price = trade.open_rate * (1.0 - STOP_LOSS)
        return stoploss_from_absolute(stop_price, current_rate, is_short=trade.is_short)

    def custom_exit(
        self,
        pair: str,
        trade,
        current_time: datetime,
        current_rate: float,
        current_profit: float,
        **kwargs,
    ):
        opened = trade.open_date_utc
        if opened.tzinfo is None:
            opened = opened.replace(tzinfo=timezone.utc)
        now = current_time
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        if now - opened >= MAX_HOLD:
            return "time_72h"
        return None

    def confirm_trade_entry(
        self,
        pair: str,
        order_type: str,
        amount: float,
        rate: float,
        time_in_force: str,
        current_time: datetime,
        entry_tag: Optional[str],
        side: str,
        **kwargs,
    ) -> bool:
        if side != "long":
            return False
        notional = amount * rate
        if _net_at_tp(notional) < MIN_NET_PROFIT_USD:
            return False

        best_pair, best_rsi = pair, self._signal_rsi(pair, current_time)
        if best_rsi is None:
            # Signal may already have been consumed from the last closed candle;
            # still allow this pair if we cannot compare.
            return True
        for other in self.dp.current_whitelist():
            if other == pair:
                continue
            rsi = self._signal_rsi(other, current_time)
            if rsi is not None and rsi < best_rsi:
                best_rsi = rsi
                best_pair = other
        return pair == best_pair

    def _signal_rsi(self, pair: str, current_time: datetime) -> Optional[float]:
        analyzed, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
        if analyzed is None or analyzed.empty:
            return None
        df = analyzed
        if "date" in df.columns:
            now = current_time
            if now.tzinfo is None:
                now = now.replace(tzinfo=timezone.utc)
            df = df.loc[df["date"] <= now]
        if df.empty:
            return None
        window = df.iloc[-2:] if len(df) >= 2 else df
        hits = window[window.get("enter_long", 0) == 1]
        if hits.empty:
            return None
        return float(hits.iloc[-1]["rsi"])
