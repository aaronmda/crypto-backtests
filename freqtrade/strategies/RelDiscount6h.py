# Port of the 2026-11-19 6h BTC-relative-discount altcoin idea
# (trading/EXPERIMENTS.md, best-on-train: L=168, z=2.5, d=0.5%, TP 6%, SL 8%,
# hold 72 bars of 6h = 18 days, BTC 6h close > EMA50). Alts only; BTC is informative.
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

import numpy as np
import pandas as pd
from pandas import DataFrame

from freqtrade.strategy import IStrategy, merge_informative_pair, stoploss_from_absolute


MAKER_FEE = 0.005
ENTRY_DISCOUNT = 0.005
TAKE_PROFIT = 0.06
STOP_LOSS = 0.08
Z_LEN = 168
Z_THRESH = 2.5
BTC_EMA = 50
MAX_HOLD = timedelta(hours=72 * 6)  # 72 bars of 6h
MIN_NET_PROFIT_USD = 0.10


def _ema(series: pd.Series, n: int) -> pd.Series:
    return series.ewm(span=n, adjust=False).mean()


def _net_at_tp(notional: float, tp: float = TAKE_PROFIT, fee: float = MAKER_FEE) -> float:
    return notional * tp - fee * notional - fee * notional * (1 + tp)


class RelDiscount6h(IStrategy):
    """Enter when log(alt/BTC) z-score over 168 6h bars is < -2.5 and BTC 6h close > EMA50."""

    INTERFACE_VERSION = 3
    timeframe = "6h"
    can_short = False
    startup_candle_count = 200
    process_only_new_candles = True
    use_exit_signal = False
    use_custom_stoploss = True
    ignore_roi_if_entry_signal = False
    position_adjustment_enable = False

    # After-fee ROI equivalent of a +6% price move at fee=0.009:
    # (1.06 * (1-0.009) - (1+0.009)) / (1+0.009) ≈ 0.041087.
    minimal_roi = {"0": 0.04109}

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
    unfilledtimeout = {"entry": 1440, "exit": 1440, "exit_timeout_count": 0, "unit": "minutes"}

    def informative_pairs(self):
        return [("BTC/USD", self.timeframe)]

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        informative = self.dp.get_pair_dataframe(pair="BTC/USD", timeframe=self.timeframe)
        informative = informative.copy()
        informative["btc_ema50"] = _ema(informative["close"], BTC_EMA)
        dataframe = merge_informative_pair(
            dataframe, informative, self.timeframe, self.timeframe, ffill=True
        )
        btc_close = dataframe["close_6h"]
        log_ratio = np.log(dataframe["close"] / btc_close)
        mean = log_ratio.rolling(Z_LEN).mean()
        std = log_ratio.rolling(Z_LEN).std()
        dataframe["rel_z"] = (log_ratio - mean) / std
        dataframe["btc_regime"] = btc_close > dataframe["btc_ema50_6h"]
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        if metadata.get("pair") == "BTC/USD":
            dataframe["enter_long"] = 0
            return dataframe
        dataframe.loc[
            (dataframe["rel_z"] < -Z_THRESH)
            & (dataframe["btc_regime"] == True)  # noqa: E712
            & (dataframe["rel_z"].notna()),
            "enter_long",
        ] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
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
            return "time_72bars"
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
        if side != "long" or pair == "BTC/USD":
            return False
        notional = amount * rate
        if _net_at_tp(notional) < MIN_NET_PROFIT_USD:
            return False
        return True
