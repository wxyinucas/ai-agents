"""Offline W9 review: keep dates with prices, and reject missing prices.

Use the current W9 Python environment when a student candidate has dependencies.
Only reads the fixtures and candidate; does not fetch data or write project files.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import sys


sys.dont_write_bytecode = True
W9 = Path(__file__).resolve().parent.parent / "week-09"


def load_candidate(path):
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location("w10_review_candidate", path)
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load candidate: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    function = getattr(module, "validate_bars", None)
    if not callable(function):
        raise ValueError("candidate must define validate_bars(rows)")
    return function


def show_rows(label, rows):
    print(f"\n{label}")
    print("time                         close")
    for row in rows:
        print(f"{str(row.get('time', '<missing>')):<28} {row.get('close', '<missing>')}")


def pairs(rows):
    return [
        (datetime.fromisoformat(row["time"].replace("Z", "+00:00")).astimezone(timezone.utc), float(row["close"]))
        for row in rows
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, default=W9 / "reference" / "checks.py")
    args = parser.parse_args()
    try:
        validate = load_candidate(args.candidate.resolve())
        with (W9 / "fixtures" / "unordered.json").open(encoding="utf-8") as stream:
            unordered = json.load(stream)
        with (W9 / "fixtures" / "missing-close.json").open(encoding="utf-8") as stream:
            missing = json.load(stream)
    except Exception as error:
        print(f"RESULT: FAIL ({type(error).__name__}: {error})")
        return 1

    failures = 0
    print("CASE 1: sort complete records; preserve each date/close pair and the original input")
    original = deepcopy(unordered)
    show_rows("Unordered input", unordered)
    try:
        result = validate(unordered)
        show_rows("Candidate output", result)
        expected = [
            (datetime(2025, 1, 2, 5, tzinfo=timezone.utc), 100.0),
            (datetime(2025, 1, 3, 5, tzinfo=timezone.utc), 110.0),
            (datetime(2025, 1, 6, 5, tzinfo=timezone.utc), 99.0),
        ]
        if pairs(result) != expected:
            raise AssertionError("expected Jan 02/100, Jan 03/110, Jan 06/99 in this order")
        if unordered != original:
            raise AssertionError("the candidate changed the original input")
    except Exception as error:
        failures += 1
        print(f"FAIL  sorting and input preservation: {type(error).__name__}: {error}")
    else:
        print("PASS  dates stay paired with prices; original input unchanged")

    print("\nCASE 2: missing close must be rejected with ValueError")
    original = deepcopy(missing)
    show_rows("Input with one missing close", missing)
    try:
        try:
            validate(missing)
        except ValueError as error:
            print(f"Candidate rejection: ValueError: {error}")
        else:
            raise AssertionError("missing close was accepted; do not invent a replacement price")
        if missing != original:
            raise AssertionError("the candidate changed the invalid input")
    except Exception as error:
        failures += 1
        print(f"FAIL  missing-close rejection: {type(error).__name__}: {error}")
    else:
        print("PASS  missing close rejected; original input unchanged")

    print(f"\nRESULT: {'FAIL' if failures else 'PASS'} ({2-failures}/2 cases)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
