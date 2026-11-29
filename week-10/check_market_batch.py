"""Verify a frozen AAPL batch offline: provenance, hashes, fields and dates."""

import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

import pandas_market_calendars as mcal


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "week-09/reference"))

from checks import validate_bars


DEFAULT_BATCH = ROOT / "data/aapl-us-2026-05-29_2026-11-29"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_batch(batch):
    metadata = json.loads((batch / "metadata.json").read_text(encoding="utf-8"))
    require(metadata["source"] == "longbridge", "expected actual Longbridge data")
    for key, expected in {"symbol": "AAPL.US", "period": "day", "adjust": "none", "session": "intraday"}.items():
        require(metadata["request"].get(key) == expected, f"unexpected request setting: {key}")
    for name in ("raw.json", "bars.csv", "calendar.json"):
        actual_hash = hashlib.sha256((batch / name).read_bytes()).hexdigest()
        require(actual_hash == metadata["sha256"][name], f"SHA256 mismatch: {name}")

    window = metadata["window"]
    require(window.get("inclusive") is True, "expected inclusive date bounds")
    frozen_calendar = json.loads((batch / "calendar.json").read_text(encoding="utf-8"))
    require(frozen_calendar["name"] == "NASDAQ", "expected NASDAQ calendar")
    calendar = mcal.get_calendar("NASDAQ")
    require(window["timezone"] == str(calendar.tz) == frozen_calendar["timezone"], "market timezone mismatch")
    require((frozen_calendar["start_date"], frozen_calendar["end_date"]) == (window["start_date"], window["end_date"]), "calendar and window bounds differ")
    expected_dates = calendar.valid_days(window["start_date"], window["end_date"]).strftime("%Y-%m-%d").tolist()
    require(frozen_calendar["session_dates"] == expected_dates, "frozen calendar differs from the installed calendar")

    market_timezone = ZoneInfo(window["timezone"])

    def local_date(row):
        return datetime.fromisoformat(row["time"].replace("Z", "+00:00")).astimezone(market_timezone).date().isoformat()

    raw_rows = validate_bars(json.loads((batch / "raw.json").read_text(encoding="utf-8")))
    with (batch / "bars.csv").open(newline="", encoding="utf-8") as stream:
        csv_rows = list(csv.DictReader(stream))
    bars = validate_bars(csv_rows)
    require([row["time"] for row in csv_rows] == [row["time"] for row in bars], "CSV timestamps must be UTC-normalized and strictly ascending")
    dates = [local_date(row) for row in bars]
    require(len(dates) == len(set(dates)), "duplicate market-local trading dates")
    missing = sorted(set(expected_dates).difference(dates))
    unexpected = sorted(set(dates).difference(expected_dates))
    require(dates == expected_dates, f"calendar coverage mismatch: missing={missing}, unexpected={unexpected}")
    selected_raw = [row for row in raw_rows if window["start_date"] <= local_date(row) <= window["end_date"]]
    require(bars == selected_raw, "CSV does not match raw response filtered to the window")
    require(metadata["raw_rows"] == len(raw_rows), "raw count mismatch")
    require(metadata["actual_rows"] == metadata["validation"]["expected_rows"] == len(bars), "selected count mismatch")
    require((metadata["first_time"], metadata["last_time"]) == (bars[0]["time"], bars[-1]["time"]), "first/last timestamp mismatch")
    require((metadata["first_trading_date"], metadata["last_trading_date"]) == (dates[0], dates[-1]), "first/last trading date mismatch")
    return {"rows": len(bars), "raw_rows": len(raw_rows), "first_date": dates[0], "last_date": dates[-1], "missing": missing, "unexpected": unexpected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, default=DEFAULT_BATCH)
    args = parser.parse_args()
    try:
        result = check_batch(args.batch)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"MARKET_BATCH_CHECK=FAIL ({error})")
        return 1
    print(f"Batch: {args.batch.resolve()}")
    print(f"AAPL.US day / adjust=none / session=intraday; raw={result['raw_rows']}; selected={result['rows']}")
    print(f"Trading dates: {result['first_date']} .. {result['last_date']}")
    print(f"Missing: {result['missing']}; unexpected: {result['unexpected']}")
    print("SHA256, numeric/OHLC checks and filtered-raw comparison: PASS")
    print("MARKET_BATCH_CHECK=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
