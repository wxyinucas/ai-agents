"""Plot saved backtest records, using an optional student-supplied adapter."""

import argparse
import importlib.util
from pathlib import Path
import sys


BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
sys.path.insert(0, str(ROOT))

from plot_adapter import load_plot_data
from project.backtest_plot import write_report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, default=ROOT / "data/aapl-us-2026-05-29_2026-11-29")
    parser.add_argument("--run", type=Path, default=BASE / "outputs/sma-aapl-20261129")
    parser.add_argument("--adapter", type=Path, help="module exporting load_plot_data(batch_dir, run_dir)")
    parser.add_argument("--out", type=Path, help="report directory; default: the chosen run directory")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        adapter = load_plot_data
        if args.adapter:
            path = args.adapter.resolve()
            spec = importlib.util.spec_from_file_location("student_plot_adapter", path)
            if spec is None or spec.loader is None:
                raise ValueError("cannot load adapter")
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            adapter = module.load_plot_data
            if not callable(adapter):
                raise ValueError("adapter must export load_plot_data(batch_dir, run_dir)")
        report = write_report(adapter(args.batch, args.run), args.out or args.run, overwrite=args.overwrite)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError, SyntaxError) as error:
        print(f"PLOT_REPORT=FAIL ({error})")
        return 1
    print(f"Report: {report.resolve()}")
    print("Open report.html in a browser; all chart assets are embedded.")
    print("Only report.html and plot-data.json were written; the strategy and account were not rerun.")
    print("PLOT_REPORT=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
