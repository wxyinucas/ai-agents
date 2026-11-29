"""Verify independent monthly dates first, then the calendar/account pipeline."""

import argparse
import importlib.util
from pathlib import Path
import sys
import unittest

from monthly_toy import select_monthly_dates
from tests.test_monthly_toy import MonthlyDateChecks
from tests.test_monthly_pipeline import MonthlyPipelineChecks


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path.resolve())
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, help="alternative select_monthly_dates implementation")
    parser.add_argument("--test-file", type=Path, help="run only this file's StudentDateChecks, without the teacher suite")
    args = parser.parse_args()
    selector = select_monthly_dates
    try:
        if args.candidate:
            module = load_module("monthly_candidate", args.candidate)
            selector = module.select_monthly_dates
            if not callable(selector):
                raise ValueError("candidate must define select_monthly_dates")
        base_checks = MonthlyDateChecks
        if args.test_file:
            module = load_module("student_monthly_tests", args.test_file)
            base_checks = module.StudentDateChecks
            if not isinstance(base_checks, type) or not issubclass(base_checks, unittest.TestCase):
                raise ValueError("test file must define StudentDateChecks(unittest.TestCase)")
        candidate_checks = type("CandidateMonthlyDateChecks", (base_checks,), {"select_dates": staticmethod(selector)})
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(candidate_checks)
        if suite.countTestCases() == 0:
            raise ValueError("no test methods found; define at least one test_* method")
    except (OSError, ValueError, AttributeError, ImportError, TypeError, SyntaxError) as error:
        print(f"MONTHLY_CHECK=FAIL ({error})")
        return 1

    print("1. Run only the chosen student tests." if args.test_file else "1. Check frozen dates, nearest-day rules, and incomplete-month skips.")
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
    dates = runner.run(suite)
    all_skipped = dates.testsRun == len(dates.skipped)
    if not dates.wasSuccessful() or all_skipped:
        if all_skipped:
            print("All tests were skipped; no date behavior was checked.")
        print("\nMONTHLY_DATES=FAIL\nMONTHLY_CHECK=FAIL")
        return 1
    print("\nMONTHLY_DATES=PASS")
    if args.candidate or args.test_file:
        # Keep a student's evidence separate from the teacher's passing suite.
        print("Chosen date checks only; integration was not run.\nMONTHLY_CHECK=PASS")
        return 0
    print("\n2. Check the installed calendar, manual ledger and W9 data adapter.")
    pipeline = runner.run(unittest.defaultTestLoader.loadTestsFromTestCase(MonthlyPipelineChecks))
    status = "PASS" if pipeline.wasSuccessful() else "FAIL"
    print(f"\nMONTHLY_BACKTEST={status}\nMONTHLY_CHECK={status}")
    return 0 if pipeline.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
