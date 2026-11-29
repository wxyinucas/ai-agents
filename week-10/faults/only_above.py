"""Deliberate error: treat staying above/below as a fresh crossing every day."""

from sma_strategy import calculate_sma
from sma_strategy import generate_sma_decisions as correct_decisions


def generate_sma_decisions(bars, short_window=5, long_window=20):
    decisions = correct_decisions(bars, short_window, long_window)
    for row in decisions:
        if row["ready"]:
            row["cross_up"] = row["short_ma"] > row["long_ma"]
            row["cross_down"] = row["short_ma"] < row["long_ma"]
            row["signal"] = "buy" if row["cross_up"] else "sell" if row["cross_down"] else "hold"
            row["reason"] = "cross_up" if row["cross_up"] else "cross_down" if row["cross_down"] else "no_cross"
    return decisions
