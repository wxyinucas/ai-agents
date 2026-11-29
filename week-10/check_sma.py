"""Check SMA/crossover intent with hand answers and the frozen AAPL dates."""

import argparse
import importlib.util
from pathlib import Path
import sys
import unittest

from check_market_batch import DEFAULT_BATCH, check_batch
from sma_strategy import run_sma_backtest
from tests.test_sma_strategy import SmaStrategyChecks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, help="Python file exporting calculate_sma and generate_sma_decisions")
    args = parser.parse_args()
    try:
        check_batch(DEFAULT_BATCH)
        checks = SmaStrategyChecks
        if args.candidate:
            path = args.candidate.resolve()
            sys.path.insert(0, str(path.parent))
            spec = importlib.util.spec_from_file_location("sma_candidate", path)
            if spec is None or spec.loader is None:
                raise ValueError("cannot import SMA candidate")
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            if not callable(module.calculate_sma) or not callable(module.generate_sma_decisions):
                raise ValueError("candidate must export calculate_sma and generate_sma_decisions")

            def candidate_backtest(bars, config, short_window=5, long_window=20):
                return run_sma_backtest(bars, config, short_window, long_window, decision_fn=module.generate_sma_decisions)

            checks = type("CandidateSmaStrategyChecks", (SmaStrategyChecks,), {
                "moving_average": staticmethod(module.calculate_sma),
                "decide": staticmethod(module.generate_sma_decisions),
                "backtest": staticmethod(candidate_backtest),
            })
    except Exception as error:
        print(f"SMA_CHECK=FAIL ({type(error).__name__}: {error})")
        return 1
    print("Hand-checkable windows: 2/3; frozen AAPL baseline: 5/20.")
    print("Candidate signals are executed by the unchanged shared accounting engine.\n")
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(checks))
    print(f"\nSMA_CHECK={'PASS' if result.wasSuccessful() else 'FAIL'}")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
