"""Verify independent monthly dates first, then the calendar/account pipeline."""

import argparse
import importlib.util
from pathlib import Path
import sys
import unittest

from monthly_toy import select_monthly_dates
from tests.test_monthly_toy import MonthlyDateChecks
from tests.test_monthly_pipeline import MonthlyPipelineChecks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, help="alternative select_monthly_dates implementation")
    args = parser.parse_args()
    selector = select_monthly_dates
    try:
        if args.candidate:
            spec = importlib.util.spec_from_file_location("monthly_candidate", args.candidate.resolve())
            if spec is None or spec.loader is None:
                raise ValueError("cannot load candidate")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            selector = module.select_monthly_dates
            if not callable(selector):
                raise ValueError("candidate must define select_monthly_dates")
    except (OSError, ValueError, AttributeError, ImportError) as error:
        print(f"MONTHLY_CHECK=FAIL ({error})")
        return 1

    candidate_checks = type("CandidateMonthlyDateChecks", (MonthlyDateChecks,), {"select_dates": staticmethod(selector)})
    print("1. Check frozen dates, nearest-day rules, and incomplete-month skips.")
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
    dates = runner.run(unittest.defaultTestLoader.loadTestsFromTestCase(candidate_checks))
    if not dates.wasSuccessful():
        print("\nMONTHLY_DATES=FAIL\nMONTHLY_CHECK=FAIL")
        return 1
    print("\nMONTHLY_DATES=PASS")
    if args.candidate:
        # The candidate replaces only the selector, not the integrated pipeline.
        print("Candidate date checks only; integration was not run.\nMONTHLY_CHECK=PASS")
        return 0
    print("\n2. Check the installed calendar, manual ledger and W9 data adapter.")
    pipeline = runner.run(unittest.defaultTestLoader.loadTestsFromTestCase(MonthlyPipelineChecks))
    status = "PASS" if pipeline.wasSuccessful() else "FAIL"
    print(f"\nMONTHLY_BACKTEST={status}\nMONTHLY_CHECK={status}")
    return 0 if pipeline.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
