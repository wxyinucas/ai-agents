"""Deliberately wrong: omit holdings when reporting account equity."""

from project.backtest import run_backtest as correct_backtest


def run_backtest(bars, signals, config):
    result = correct_backtest(bars, signals, config)
    initial = result["summary"]["initial_cash"]
    for row in result["daily"]:
        row["equity"] = row["cash"]
        row["pnl"] = row["equity"] - initial
    if result["daily"]:
        result["summary"]["final_equity"] = result["daily"][-1]["equity"]
        result["summary"]["pnl"] = result["daily"][-1]["pnl"]
    return result
