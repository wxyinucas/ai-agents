"""Offline accounting checks; calendar selection and strategy signals are separate."""

import argparse
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import sys
import unittest


sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
sys.path.insert(0, str(ROOT))

from project.backtest import run_backtest
from project.tests.test_backtest import BacktestChecks


def load_candidate(path):
    path = path.resolve()
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location("candidate_backtest", path)
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot import candidate: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    engine = getattr(module, "run_backtest", None)
    if not callable(engine):
        raise ValueError("candidate must define run_backtest(bars, signals, config)")
    return engine


class W10KnownAnswer(unittest.TestCase):
    engine = staticmethod(run_backtest)

    def test_configured_round_trip_matches_the_manual_ledger(self):
        config = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["initial_cash"], 50000, "W10 baseline configuration changed")
        self.assertEqual(config["planned_shares"], 10, "W10 baseline configuration changed")
        scenario = json.loads((BASE / "fixtures" / "ledger-roundtrip.json").read_text(encoding="utf-8"))
        result = self.engine(scenario["bars"], scenario["signals"], config)
        self.assertEqual([r["date"] for r in result["daily"]], ["2025-01-02", "2025-01-03", "2025-01-15"])
        self.assertEqual([r["cash"] for r in result["daily"]], [Decimal(49000), Decimal(49000), Decimal(50100)])
        self.assertEqual([r["position"] for r in result["daily"]], [10, 10, 0])
        self.assertEqual([r["equity"] for r in result["daily"]], [Decimal(50000), Decimal(50050), Decimal(50100)])
        self.assertEqual([r["pnl"] for r in result["daily"]], [Decimal(0), Decimal(50), Decimal(100)])
        self.assertEqual(result["summary"], {
            "initial_cash": Decimal(50000), "final_cash": Decimal(50100), "final_position": 0,
            "final_equity": Decimal(50100), "pnl": Decimal(100), "trade_count": 2,
        })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, help="Python file defining an alternative run_backtest")
    args = parser.parse_args()
    try:
        engine = load_candidate(args.candidate) if args.candidate else run_backtest
    except Exception as error:
        print(f"ACCOUNTING_CHECK=FAIL ({type(error).__name__}: {error})", file=sys.stderr)
        return 1

    suite = unittest.TestSuite()
    loader = unittest.TestLoader()
    for base in [BacktestChecks, W10KnownAnswer]:
        candidate_checks = type(f"Candidate{base.__name__}", (base,), {"engine": staticmethod(engine)})
        suite.addTests(loader.loadTestsFromTestCase(candidate_checks))
    print("Offline accounting checks: dates and buy/sell signals are given inputs.")
    print("These checks do not validate monthly date selection, SMA signals, or future profitability.\n")
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    print(f"\nACCOUNTING_CHECK={'PASS' if result.wasSuccessful() else 'FAIL'}")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
