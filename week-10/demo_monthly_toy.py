"""Preview monthly dates, run the Toy, and export its reproducible records."""

import argparse
import json
from pathlib import Path
import sys

from demo_backtest import json_value, write_csv
from monthly_toy import read_w9_batch, run_monthly_backtest


BASE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--fixture", type=Path, help="labeled monthly-toy fixture JSON")
    inputs.add_argument("--batch", type=Path, help="existing W9 directory with bars.csv and metadata.json")
    parser.add_argument("--calendar", help="exchange calendar; required for a W9 batch")
    parser.add_argument("--config", type=Path, default=BASE / "config.json")
    parser.add_argument("--out", type=Path, default=BASE / "outputs" / "monthly-toy")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        if args.out.exists() and not args.overwrite:
            raise ValueError(f"output already exists: {args.out}; choose --out or use --overwrite")
        config = json.loads(args.config.read_text(encoding="utf-8"))
        if args.batch is not None:
            if not args.calendar:
                raise ValueError("--batch requires an explicit --calendar for the stock's exchange")
            calendar_name = args.calendar
            bars, metadata = read_w9_batch(args.batch, calendar_name)
            provenance = {"source": metadata["source"], "batch": str(args.batch.resolve()), "metadata": metadata}
        else:
            fixture_path = args.fixture or BASE / "fixtures" / "monthly-toy.json"
            fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
            if fixture.get("source") != "fixture" or fixture.get("scope") != "monthly-toy":
                raise ValueError("expected a labeled monthly-toy synthetic fixture")
            calendar_name = args.calendar or fixture["calendar"]
            bars = fixture["bars"]
            provenance = {"source": "fixture", "input": str(fixture_path.resolve()), "description": fixture["description"]}
        result = run_monthly_backtest(bars, config, calendar_name)
        print(f"MONTHLY TOY — source={provenance['source']}; calendar={calendar_name}")
        print("month    buy_date    sell_date   status   reason")
        for row in result["plan"]:
            print(f"{row['month']}  {row['buy_date']}  {row['sell_date']}  {row['status']:<7}  {row['reason']}")
        print("\ndate        side  shares  price  cash_after")
        for row in result["trades"]:
            print(f"{row['date']}  {row['side']:<4}  {row['shares']:>6}  {row['price']:>5}  {row['cash_after']}")

        args.out.mkdir(parents=True, exist_ok=True)
        write_csv(args.out / "plan.csv", result["plan"], ["month", "buy_date", "sell_date", "status", "reason"])
        write_csv(args.out / "trades.csv", result["trades"], [
            "date", "side", "shares", "price", "fee", "cash_before", "cash_after", "position_before", "position_after",
        ])
        write_csv(args.out / "daily.csv", result["daily"], [
            "date", "close", "signal", "sim_price", "requested_shares", "executed_shares", "status",
            "cash_before", "position_before", "cash", "position", "market_value", "equity", "pnl",
        ])
        (args.out / "calendar.json").write_text(
            json.dumps(result["calendar"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        summary = {"strategy": "monthly-toy", **provenance, "calendar": calendar_name, "config": config, **result["summary"]}
        (args.out / "summary.json").write_text(
            json.dumps(summary, default=json_value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        print(f"\nFinal equity: {result['summary']['final_equity']}; PnL: {result['summary']['pnl']}; trades: {result['summary']['trade_count']}")
        print(f"Output: {args.out.resolve()}")
        return 0
    except (ValueError, KeyError, TypeError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
