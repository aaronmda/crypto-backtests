# WickCatcher1h — research 2026-11-25 (see ./EXPERIMENTS.md and the research workdir).
# PAPER / DRY-RUN ONLY.
# Idea: keep a post-only limit BUY resting X% below the last closed 1h candle on EVERY whitelisted pair
# (re-placed each hour) to catch flash wicks / liquidation cascades; exit with a limit sell +5% above the fill;
# 48h time stop. No price stop. Spot, long only. One slot per pair (max_open_trades = number of pairs).
# Per-pair discount comes from config key "wick": {"default_discount": 0.05, "pair_discount": {"BONK/USD": 0.07, ...}}.
# BACKTESTS (own engine, Coinbase US Intro 0.5% maker / 0.9% taker): majors, 11 pairs, $200:
#   Nov23-24 +$36.47, Nov24-25 +$35.64, Nov25-26 (held-out) +$29.28. Freqtrade backtest cross-check: +$49.6 / +$39.1 / +$33.4.
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from typing import Optional
from pandas import DataFrame
from freqtrade.strategy import IStrategy

TAKE_PROFIT = 0.05            # +5% price move from the fill
MAX_HOLD = timedelta(hours=48)
FEE = 0.005                   # maker on both legs; the config "fee" should be 0.005
ROI = round(((1 + TAKE_PROFIT) * (1 - FEE) - (1 + FEE)) / (1 + FEE), 5)   # after-fee ROI equal to a +5% move


class WickCatcher1h(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1h"
    can_short = False
    startup_candle_count = 2
    process_only_new_candles = True
    use_exit_signal = True    # REQUIRED: Freqtrade only calls custom_exit (the 48h time stop) when this is True
    exit_profit_only = False
    ignore_roi_if_entry_signal = False   # entry signal is always on; ROI must still fire
    minimal_roi = {"0": ROI}
    stoploss = -0.99          # no price stop (time stop only), as in the backtest
    trailing_stop = False
    order_types = {"entry": "limit", "exit": "limit", "stoploss": "market", "stoploss_on_exchange": False,
                   "emergency_exit": "market", "force_exit": "market", "force_entry": "limit"}
    order_time_in_force = {"entry": "GTC", "exit": "GTC"}
    unfilledtimeout = {"entry": 59, "exit": 60, "exit_timeout_count": 0, "unit": "minutes"}

    def _disc(self, pair: str) -> float:
        w = self.config.get("wick", {})
        return float(w.get("pair_discount", {}).get(pair, w.get("default_discount", 0.05)))

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["bid_px"] = dataframe["close"] * (1.0 - self._disc(metadata["pair"]))
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["enter_long"] = (dataframe["volume"] > 0).astype(int)
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["exit_long"] = 0
        return dataframe

    def custom_entry_price(self, pair: str, trade, current_time: datetime, proposed_rate: float,
                           entry_tag: Optional[str], side: str, **kwargs) -> float:
        df, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
        px = float(df["bid_px"].iloc[-1]) if df is not None and len(df) else proposed_rate * (1.0 - self._disc(pair))
        return min(px, proposed_rate * 0.999)   # never at/above market (post-only)

    def custom_exit(self, pair: str, trade, current_time: datetime, current_rate: float,
                    current_profit: float, **kwargs):
        opened = trade.open_date_utc
        if opened.tzinfo is None:
            opened = opened.replace(tzinfo=timezone.utc)
        now = current_time if current_time.tzinfo else current_time.replace(tzinfo=timezone.utc)
        if now - opened >= MAX_HOLD:
            return "time_48h"
        return None
