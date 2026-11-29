"""Run the configured SMA crossover on the fixed local AAPL batch."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from check_market_batch import DEFAULT_BATCH, check_batch
from demo_backtest import json_value, write_csv
from monthly_toy import read_w9_batch
from sma_strategy import run_sma_backtest


BASE = Path(__file__).resolve().parent
DAILY_FIELDS = [
    "date", "close", "signal", "sim_price", "requested_shares", "executed_shares", "status",
    "cash_before", "position_before", "cash", "position", "market_value", "equity", "pnl",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--batch", type=Path, default=DEFAULT_BATCH)
    inputs.add_argument("--fixture", type=Path, help="labeled synthetic SMA example; use explicit small windows")
    parser.add_argument("--calendar", default="NASDAQ")
    parser.add_argument("--config", type=Path, default=BASE / "config.json")
    parser.add_argument("--strategy-config", type=Path, default=BASE / "sma_config.json")
    parser.add_argument("--short-window", type=int)
    parser.add_argument("--long-window", type=int)
    parser.add_argument("--out", type=Path, default=BASE / "outputs/sma-aapl-20261129")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        if args.out.exists() and not args.overwrite:
            raise ValueError(f"output already exists: {args.out}; choose --out or use --overwrite")
        if args.fixture is None and args.batch.resolve() == DEFAULT_BATCH.resolve():
            if args.calendar != "NASDAQ":
                raise ValueError("the fixed AAPL batch uses the NASDAQ calendar")
            check_batch(args.batch)
        config = json.loads(args.config.read_text(encoding="utf-8"))
        parameters = json.loads(args.strategy_config.read_text(encoding="utf-8"))
        short_window = parameters["short_window"] if args.short_window is None else args.short_window
        long_window = parameters["long_window"] if args.long_window is None else args.long_window
        if args.fixture is not None:
            fixture = json.loads(args.fixture.read_text(encoding="utf-8"))
            if fixture.get("source") != "fixture" or fixture.get("scope") != "sma-crossover":
                raise ValueError("expected a labeled sma-crossover fixture")
            bars = fixture["bars"]
            metadata = {"source": "fixture"}
            provenance = {"input": str(args.fixture.resolve()), "description": fixture["description"], "calendar": None}
            input_file = args.fixture
        else:
            bars, metadata = read_w9_batch(args.batch, args.calendar)
            provenance = {"batch_id": metadata.get("batch_id"), "batch": str(args.batch.resolve()), "calendar": args.calendar}
            input_file = args.batch / "bars.csv"
        result = run_sma_backtest(bars, config, short_window, long_window)
        parameters = {"short_window": short_window, "long_window": long_window, "price_field": "close", "full_windows": True}
        print(f"SMA CROSS — source={metadata['source']}; windows={short_window}/{long_window}; rows={len(bars)}")
        print("date        event       short_ma    long_ma     signal  status          shares  cash        equity")
        for row in result["decisions"]:
            if row["cross_up"] or row["cross_down"]:
                print(
                    f"{row['date']}  {row['reason']:<10}  {row['short_ma']:>10.4f}  {row['long_ma']:>10.4f}  "
                    f"{row['signal']:<6}  {row['status']:<14}  {row['executed_shares']:>6}  {row['cash']:>10}  {row['equity']}"
                )
        args.out.mkdir(parents=True, exist_ok=True)
        write_csv(args.out / "decisions.csv", result["decisions"], [
            "date", "prev_date", "close", "short_window", "long_window", "short_ma", "long_ma",
            "prev_short_ma", "prev_long_ma", "ready", "cross_up", "cross_down", "signal", "reason",
            *[field for field in DAILY_FIELDS if field not in ("date", "close", "signal")],
        ])
        write_csv(args.out / "daily.csv", result["daily"], DAILY_FIELDS)
        write_csv(args.out / "trades.csv", result["trades"], [
            "date", "side", "shares", "price", "fee", "cash_before", "cash_after", "position_before", "position_after",
        ])
        summary = {
            "strategy": "sma-cross", "source": metadata["source"], **provenance,
            "input_sha256": hashlib.sha256(input_file.read_bytes()).hexdigest(),
            "parameters": parameters, "config": config, **result["summary"],
        }
        (args.out / "summary.json").write_text(json.dumps(summary, default=json_value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        first_ready = next((row["date"] for row in result["decisions"] if row["ready"]), None)
        print(f"\nFirst date with both current and previous means: {first_ready}")
        print(f"Trades: {result['summary']['trade_count']}; final shares: {result['summary']['final_position']}")
        print(f"Final cash: {result['summary']['final_cash']}; equity: {result['summary']['final_equity']}; PnL: {result['summary']['pnl']}")
        print(f"Output: {args.out.resolve()}")
        return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
