"""Run the W10 synthetic accounting example and export its actual results."""

from __future__ import annotations

import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import sys


sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent))

from project.backtest import run_backtest


def json_value(value):
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"cannot serialize {type(value).__name__}")


def write_csv(path, rows, columns):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=BASE / "fixtures" / "ledger-roundtrip.json")
    parser.add_argument("--config", type=Path, default=BASE / "config.json")
    parser.add_argument("--out", type=Path, help="output folder (default: week-10/outputs/<scenario filename>)")
    parser.add_argument("--overwrite", action="store_true", help="replace the three derived output files")
    args = parser.parse_args()
    try:
        scenario = json.loads(args.scenario.read_text(encoding="utf-8"))
        config = json.loads(args.config.read_text(encoding="utf-8"))
        if scenario.get("source") != "fixture" or scenario.get("scope") != "accounting-only":
            raise ValueError("this demo expects a labeled, synthetic accounting-only scenario")
        out = args.out if args.out is not None else BASE / "outputs" / args.scenario.stem
        if out.exists() and not args.overwrite:
            raise ValueError(f"output already exists: {out}; choose --out or use --overwrite")
        result = run_backtest(scenario["bars"], scenario["signals"], config)
        out.mkdir(parents=True, exist_ok=True)
        write_csv(out / "trades.csv", result["trades"], [
            "date", "side", "shares", "price", "fee", "cash_before", "cash_after", "position_before", "position_after",
        ])
        write_csv(out / "daily.csv", result["daily"], [
            "date", "close", "signal", "sim_price", "requested_shares", "executed_shares", "status",
            "cash_before", "position_before", "cash", "position", "market_value", "equity", "pnl",
        ])
        summary = {
            "source": scenario["source"],
            "scope": scenario["scope"],
            "scenario": args.scenario.stem,
            "config": config,
            **result["summary"],
        }
        (out / "summary.json").write_text(
            json.dumps(summary, default=json_value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
        )
        print("SYNTHETIC ACCOUNTING DEMO — buy/sell signals are given, not calculated by a strategy.")
        print("date          signal  shares  cash        market_value  equity      pnl")
        for row in result["daily"]:
            print(
                f"{row['date']}  {row['signal']:<6}  {row['position']:>6}  "
                f"{str(row['cash']):>10}  {str(row['market_value']):>12}  "
                f"{str(row['equity']):>10}  {str(row['pnl']):>8}"
            )
        print(f"\nTrades: {result['summary']['trade_count']}")
        print(f"Output: {out.resolve()}")
        return 0
    except (ValueError, KeyError, TypeError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
