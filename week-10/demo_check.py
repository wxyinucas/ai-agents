"""Run a small, offline strategy experiment with Python's standard library.

This script only reads the supplied files. It does not create project files,
fetch prices, submit orders, or modify the candidate.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
from pathlib import Path
import sys


sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent


def load_candidate(path):
    spec = importlib.util.spec_from_file_location("w10_candidate", path)
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load candidate: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    function = getattr(module, "decide_targets", None)
    if not callable(function):
        raise ValueError("candidate must define decide_targets(closes, window=3, units=200)")
    return function


def call(function, closes, window=3, units=200):
    result = function(list(closes), window=window, units=units)
    if not isinstance(result, list) or len(result) != len(closes):
        raise ValueError("candidate must return one target per input as a list")
    return result


def require_equal(actual, expected):
    if actual != expected:
        raise AssertionError(f"expected {expected!r}; got {actual!r}")


def show_table(label, closes, targets, window=3):
    print(f"\n{label}")
    print("step   close   mean_by_spec   candidate_target")
    for index, (close, target) in enumerate(zip(closes, targets)):
        mean = "NONE" if index + 1 < window else f"{sum(closes[index-window+1:index+1]) / window:.3f}"
        target_text = "NONE" if target is None else str(target)
        print(f"{index+1:>4} {close:>7g} {mean:>14} {target_text:>18}")


def run_checks(function, closes):
    def known_answer():
        require_equal(call(function, closes), [None, None, 200, 0, 0])

    def short_window():
        require_equal(call(function, []), [])
        require_equal(call(function, [98, 99]), [None, None])

    def equality():
        require_equal(call(function, [100, 100, 100]), [None, None, 0])

    def appended_future():
        before = call(function, closes)
        after = call(function, closes + [1000])
        require_equal(after[: len(closes)], before)

    def changed_future():
        before = call(function, closes)
        after = call(function, closes[:-1] + [1000])
        require_equal(after[:-1], before[:-1])

    def changed_window():
        require_equal(call(function, closes, window=2), [None, 200, 200, 0, 0])

    def changed_units():
        require_equal(call(function, closes, units=500), [None, None, 500, 0, 0])

    def classroom_window():
        require_equal(call(function, closes, window=4), [None, None, None, 0, 0])

    def classroom_units():
        require_equal(call(function, closes, units=100), [None, None, 100, 0, 0])

    checks = [
        ("known answer", known_answer),
        ("incomplete window", short_window),
        ("equality does not trigger", equality),
        ("appending future data preserves earlier targets", appended_future),
        ("changing future data preserves earlier targets", changed_future),
        ("window=2", changed_window),
        ("units=500", changed_units),
        ("window=4", classroom_window),
        ("units=100", classroom_units),
    ]
    failures = 0
    print("\nChecks")
    for name, check in checks:
        try:
            check()
        except Exception as error:
            failures += 1
            print(f"FAIL  {name}: {type(error).__name__}: {error}")
        else:
            print(f"PASS  {name}")
    print(f"\nRESULT: {'FAIL' if failures else 'PASS'} ({len(checks)-failures}/{len(checks)} checks)")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--candidate",
        type=Path,
        default=BASE / "reference" / "strategy.py",
        help="Python file defining decide_targets (default: the teacher reference)",
    )
    parser.add_argument(
        "--future-close",
        type=float,
        default=1000,
        help="replace the last close in the displayed experiment only (default: 1000); checks keep their fixed inputs",
    )
    args = parser.parse_args()
    try:
        function = load_candidate(args.candidate.resolve())
        with (BASE / "fixtures" / "closes.csv").open(newline="", encoding="utf-8") as stream:
            closes = [float(row["close"]) for row in csv.DictReader(stream)]
        before = call(function, closes)
        changed = closes[:-1] + [args.future_close]
        after = call(function, changed)
        print("W10: close > trailing mean => target 200; otherwise 0; incomplete window => NONE")
        print("Means below follow the specification; targets come from your candidate.")
        show_table("Original data", closes, before)
        show_table(f"Only the last close changed to {args.future_close:g}", changed, after)
        print(f"\nStep 3 target: before={before[2]!r}; after={after[2]!r}; expected=200 in both")
        return run_checks(function, closes)
    except Exception as error:
        print(f"\nRESULT: FAIL ({type(error).__name__}: {error})", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
