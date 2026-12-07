"""All tunables in one place. Values come from the backtest in ./backtest
(see candidate_report.txt). Backtest results are NOT a guarantee of future returns."""
from dataclasses import dataclass, field
from pathlib import Path

BOT_DIR = Path(__file__).resolve().parent

@dataclass
class Config:
    # Universe: liquid Coinbase USD spot pairs. One position at a time across all of them.
    pairs: list = field(default_factory=lambda: ["DOGE-USD", "XLM-USD", "BTC-USD", "ETH-USD", "SOL-USD",
                                                  "XRP-USD", "AVAX-USD", "LINK-USD", "SUI-USD", "ADA-USD"])
    quote_currency: str = "USD"
    regime_product: str = "BTC-USD"        # only buy dips while BTC 1h close > BTC 1h EMA(200)
    granularity: str = "ONE_HOUR"
    bar_seconds: int = 3600

    # Signal: oversold mean reversion ("mid" variant; re-selected 2026-11-13 for $0.10 target, see backtest/candidate_report_010.txt)
    bb_len: int = 20
    bb_k: float = 2.0          # close below lower Bollinger band (20, 2.0)
    rsi_len: int = 14
    rsi_max: float = 25.0      # and Wilder RSI(14) < 25
    entry_discount: float = 0.005  # post-only limit buy 0.5% below signal close
    entry_timeout_bars: int = 4    # cancel unfilled entry after 4 bars

    # Exits (fractions of fill price)
    take_profit: float = 0.035     # maker limit sell +3.5%
    stop_loss: float = 0.08        # stop -8%
    max_hold_bars: int = 72        # time stop: market sell after 72h

    # Fees (Coinbase "Intro" tier as of 2026-11-13) and slippage assumptions
    maker_fee: float = 0.005
    taker_fee: float = 0.009
    slippage: float = 0.001

    # Risk limits
    min_net_profit_usd: float = 0.10    # refuse entries whose TP would net less than this
    daily_loss_limit_usd: float = 3.0   # no new entries for the rest of the UTC day after this realized loss
    max_total_loss_usd: float = 6.0     # halt bot entirely (manual reset) after this cumulative realized loss
    max_position_usd: float = 40.0      # hard cap on notional regardless of balance
    size_safety: float = 0.995          # leave a little quote balance for rounding/fees
    stop_watchdog_buffer: float = 0.005 # software stop fires if bid < stop*(1-buffer) and the exchange stop hasn't

    # Runtime
    poll_seconds: int = 30
    paper_start_quote: float = 30.77
    kill_file: Path = BOT_DIR / "KILL"
    state_dir: Path = BOT_DIR / "state"
    log_dir: Path = BOT_DIR / "logs"
