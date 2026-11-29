"""Trailing SMA crossover decisions; accounting remains in project/backtest.py."""

from collections.abc import Mapping
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from project.backtest import run_backtest


def _window(value):
    if type(value) is not int or value <= 0:
        raise ValueError("window must be a positive integer")
    return value


def _close(value):
    if isinstance(value, bool):
        raise ValueError("close must be a finite positive number")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("close must be a finite positive number") from None
    if not result.is_finite() or result <= 0:
        raise ValueError("close must be a finite positive number")
    return result


def calculate_sma(closes, window):
    """Use the full trailing window, including today; insufficient rows are None."""
    _window(window)
    values = [_close(value) for value in closes]
    means = [None] * len(values)
    for index in range(window - 1, len(values)):
        means[index] = sum(values[index - window + 1:index + 1], Decimal(0)) / window
    return means


def generate_sma_decisions(bars, short_window=5, long_window=20):
    """Record each day's actual inputs and crossing calculation, before fills.

    A crossing requires both today's and the previous observation's means.
    A buy/sell signal is a request; the accounting engine applies position and
    cash restrictions. Staying above the long mean is not a new crossing.
    """
    _window(short_window)
    _window(long_window)
    if short_window >= long_window:
        raise ValueError("short_window must be smaller than long_window")
    if not isinstance(bars, list):
        raise ValueError("bars must be a list")
    previous_date = None
    for bar in bars:
        if not isinstance(bar, Mapping) or not {"date", "close"}.issubset(bar):
            raise ValueError("each bar requires date and close")
        label = bar["date"]
        try:
            canonical = date.fromisoformat(label).isoformat()
        except (ValueError, TypeError):
            raise ValueError("date must be a YYYY-MM-DD label") from None
        if label != canonical or (previous_date is not None and label <= previous_date):
            raise ValueError("dates must be normalized, unique and strictly increasing")
        previous_date = label
    closes = [_close(bar["close"]) for bar in bars]
    short_means = calculate_sma(closes, short_window)
    long_means = calculate_sma(closes, long_window)
    decisions = []
    for index, bar in enumerate(bars):
        short_ma = short_means[index]
        long_ma = long_means[index]
        previous_short = short_means[index - 1] if index else None
        previous_long = long_means[index - 1] if index else None
        ready = all(value is not None for value in (short_ma, long_ma, previous_short, previous_long))
        cross_up = bool(ready and previous_short <= previous_long and short_ma > long_ma)
        cross_down = bool(ready and previous_short >= previous_long and short_ma < long_ma)
        signal = "buy" if cross_up else "sell" if cross_down else "hold"
        reason = "warmup" if not ready else "cross_up" if cross_up else "cross_down" if cross_down else "no_cross"
        decisions.append({
            "date": bar["date"], "prev_date": bars[index - 1]["date"] if index else None,
            "close": closes[index], "short_window": short_window, "long_window": long_window,
            "short_ma": short_ma, "long_ma": long_ma,
            "prev_short_ma": previous_short, "prev_long_ma": previous_long,
            "ready": ready, "cross_up": cross_up, "cross_down": cross_down,
            "signal": signal, "reason": reason,
        })
    return decisions


def run_sma_backtest(bars, config, short_window=5, long_window=20, *, decision_fn=None):
    """Pass generated signals to the existing engine and join its actual ledger.

    decision_fn is an optional test seam for checking another strategy without
    replacing the shared accounting code.
    """
    run_backtest(bars, {}, config)
    strategy = decision_fn or generate_sma_decisions
    decisions = strategy(bars, short_window=short_window, long_window=long_window)
    if not isinstance(decisions, list) or len(decisions) != len(bars):
        raise ValueError("strategy must return one decision for each input bar")
    signals = {}
    for bar, decision in zip(bars, decisions):
        if decision["date"] != bar["date"]:
            raise ValueError("decision dates must align with input bars")
        signals[bar["date"]] = decision["signal"]
    result = run_backtest(bars, signals, config)
    return {
        **result,
        "signals": signals,
        # Store indicators with the ACTUAL account outcome from this run.
        # A future plot should read these records rather than rerun a strategy.
        "decisions": [{**decision, **ledger} for decision, ledger in zip(decisions, result["daily"])],
    }
