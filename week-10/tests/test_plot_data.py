"""Check plotting data meanings, independent of chart structure or styling."""

from copy import deepcopy
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest


WEEK = Path(__file__).resolve().parents[1]
ROOT = WEEK.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(WEEK))

from project.plot_data import aggregate_weekly_bars, prepare_plot_data


def sample_payload():
    dates = ["2025-12-29", "2025-12-30", "2025-12-31", "2026-01-02", "2026-01-05"]
    bars = [
        {"date": day, "open": str(close - 1), "high": str(close + 1), "low": str(close - 1), "close": str(close)}
        for day, close in zip(dates, [9, 10, 11, 12, 13])
    ]
    bars[0]["low"] = "7"
    bars[0]["high"] = "11"
    daily = []
    states = [
        ("hold", "hold", "100", 0, "100", 0, 0, "0", "100", "0"),
        ("buy", "filled", "100", 0, "90", 1, 1, "10", "100", "0"),
        ("hold", "hold", "90", 1, "90", 1, 0, "11", "101", "1"),
        ("sell", "filled", "90", 1, "102", 0, 1, "0", "102", "2"),
        ("hold", "hold", "102", 0, "102", 0, 0, "0", "102", "2"),
    ]
    for bar, state in zip(bars, states):
        signal, status, cash_before, position_before, cash, position, executed, market_value, equity, pnl = state
        daily.append({
            "date": bar["date"], "close": bar["close"], "signal": signal,
            "status": status, "sim_price": bar["close"],
            "requested_shares": executed, "executed_shares": executed,
            "cash_before": cash_before, "position_before": position_before,
            "cash": cash, "position": position, "market_value": market_value,
            "equity": equity, "pnl": pnl,
        })
    trades = [
        {"date": dates[1], "side": "buy", "shares": 1, "price": "10", "fee": "0",
         "cash_before": "100", "cash_after": "90", "position_before": 0, "position_after": 1},
        {"date": dates[3], "side": "sell", "shares": 1, "price": "12", "fee": "0",
         "cash_before": "90", "cash_after": "102", "position_before": 1, "position_after": 0},
    ]
    # These opaque recorded indicators must be transported, not recomputed.
    decisions = [
        {**row, "short_ma": None if index == 0 else "9.123400",
         "long_ma": "" if index < 2 else "10.987600",
         "prev_short_ma": None, "prev_long_ma": None,
         "ready": "False" if index < 2 else "True",
         "cross_up": "True" if row["signal"] == "buy" else "False",
         "cross_down": "True" if row["signal"] == "sell" else "False"}
        for index, row in enumerate(daily)
    ]
    return {
        "meta": {
            "strategy": "external-recorded-example", "symbol": "SYNTHETIC",
            "source": "fixture", "initial_cash": "100", "final_cash": "102",
            "final_position": 0, "final_equity": "102", "pnl": "2", "trade_count": 2,
            "config": {"initial_cash": 100, "planned_shares": 1, "fee_rate": 0,
                       "valuation_price": "close", "liquidate_at_end": False},
        },
        "bars": bars, "daily": daily, "trades": trades, "decisions": decisions,
    }


class PlotDataChecks(unittest.TestCase):
    def test_weekly_ohlc_uses_first_open_extrema_last_close_across_year(self):
        payload = sample_payload()
        weekly = aggregate_weekly_bars(payload["bars"])
        self.assertEqual(weekly, [
            {"date": "2025-12-29", "start_date": "2025-12-29", "end_date": "2026-01-02",
             "dates": ["2025-12-29", "2025-12-30", "2025-12-31", "2026-01-02"],
             "open": "8", "high": "13", "low": "7", "close": "12"},
            {"date": "2026-01-05", "start_date": "2026-01-05", "end_date": "2026-01-05",
             "dates": ["2026-01-05"], "open": "12", "high": "14", "low": "12", "close": "13"},
        ])

    def test_partial_first_week_and_month_boundary_do_not_merge_weeks(self):
        bars = [
            {"date": "2026-05-29", "open": "8", "high": "9", "low": "7", "close": "8"},
            {"date": "2026-06-01", "open": "9", "high": "10", "low": "8", "close": "9"},
            {"date": "2026-06-02", "open": "9", "high": "11", "low": "8.5", "close": "10"},
        ]
        weekly = aggregate_weekly_bars(bars)
        self.assertEqual([row["dates"] for row in weekly], [["2026-05-29"], ["2026-06-01", "2026-06-02"]])
        self.assertEqual((weekly[1]["open"], weekly[1]["high"], weekly[1]["low"], weekly[1]["close"]), ("9", "11", "8", "10"))

    def test_price_extrema_compare_numbers_not_digit_strings(self):
        bars = [
            {"date": "2026-06-01", "open": "8", "high": "9", "low": "7", "close": "8.5"},
            {"date": "2026-06-02", "open": "8.5", "high": "10", "low": "8", "close": "9.5"},
            {"date": "2026-06-03", "open": "9", "high": "9.5", "low": "8.5", "close": "9.25"},
        ]
        original = deepcopy(bars)
        weekly = aggregate_weekly_bars(bars)
        self.assertEqual((weekly[0]["high"], weekly[0]["low"], weekly[0]["close"]), ("10", "7", "9.25"))
        self.assertEqual(bars, original)

    def test_preparation_keeps_daily_account_and_actual_trades_unchanged(self):
        payload = sample_payload()
        original = deepcopy(payload)
        prepared = prepare_plot_data(payload)
        self.assertEqual(payload, original)
        self.assertEqual(prepared["daily"], original["daily"])
        self.assertEqual(prepared["trades"], original["trades"])
        self.assertEqual(prepared["meta"], original["meta"])
        self.assertEqual([row["equity"] for row in prepared["daily"]], ["100", "100", "101", "102", "102"])
        self.assertEqual(prepared["decisions"][2]["short_ma"], "9.123400")
        self.assertEqual(prepared["decisions"][2]["long_ma"], "10.987600")
        self.assertIsNone(prepared["decisions"][1]["long_ma"])
        self.assertFalse(prepared["decisions"][1]["ready"])
        self.assertTrue(prepared["decisions"][2]["ready"])
        self.assertFalse(prepared["decisions"][0]["cross_up"])

    def test_misaligned_or_repeated_dates_are_rejected(self):
        cases = []
        duplicate = sample_payload()
        duplicate["bars"][1]["date"] = duplicate["bars"][0]["date"]
        cases.append(duplicate)
        reversed_bars = sample_payload()
        reversed_bars["bars"].reverse()
        cases.append(reversed_bars)
        wrong_daily = sample_payload()
        wrong_daily["daily"][2]["date"] = "2025-12-30"
        cases.append(wrong_daily)
        wrong_decision = sample_payload()
        wrong_decision["decisions"][2]["date"] = "2026-01-02"
        cases.append(wrong_decision)
        for index, payload in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(ValueError):
                prepare_plot_data(payload)

    def test_nonfinite_prices_and_invalid_ohlc_are_rejected(self):
        cases = []
        for bad in ("NaN", "Infinity", "-Infinity"):
            payload = sample_payload()
            payload["bars"][0]["high"] = bad
            cases.append(payload)
        bad_range = sample_payload()
        bad_range["bars"][1]["low"] = "10.5"
        cases.append(bad_range)
        for index, payload in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(ValueError):
                prepare_plot_data(payload)

    def test_bad_account_or_trade_correspondence_is_not_repaired_by_viewer(self):
        cases = []
        bad_total = sample_payload()
        bad_total["daily"][2]["equity"] = "999"
        cases.append(bad_total)
        wrong_trade = sample_payload()
        wrong_trade["trades"][0]["cash_after"] = "91"
        cases.append(wrong_trade)
        wrong_shares = sample_payload()
        wrong_shares["trades"][1]["shares"] = 2
        cases.append(wrong_shares)
        wrong_decision = sample_payload()
        wrong_decision["decisions"][1]["equity"] = "99"
        cases.append(wrong_decision)
        for index, payload in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(ValueError):
                prepare_plot_data(payload)

    def test_actual_sma_adapter_preserves_the_frozen_run_records(self):
        from monthly_toy import read_w9_batch
        from sma_strategy import run_sma_backtest

        spec = importlib.util.spec_from_file_location("teacher_plot_adapter", WEEK / "plot_adapter.py")
        adapter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adapter)
        batch = ROOT / "data/aapl-us-2026-05-29_2026-11-29"
        # Prepare input files in scratch space, so a fresh clone does not need
        # ignored outputs. Strategy correctness has its own independent tests;
        # here the oracle is the actual saved record, copied without recomputing.
        bars, _ = read_w9_batch(batch, "NASDAQ")
        config = json.loads((WEEK / "config.json").read_text(encoding="utf-8"))
        result = run_sma_backtest(bars, config)
        with TemporaryDirectory(prefix="plot-records-") as folder:
            run = Path(folder)
            for key in ("daily", "trades", "decisions"):
                with (run / f"{key}.csv").open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.DictWriter(stream, fieldnames=list(result[key][0]))
                    writer.writeheader()
                    writer.writerows(result[key])
            summary = {
                "strategy": "sma-cross", "source": "longbridge", "calendar": "NASDAQ",
                "parameters": {"short_window": 5, "long_window": 20}, "config": config,
                "input_sha256": hashlib.sha256((batch / "bars.csv").read_bytes()).hexdigest(),
                **result["summary"],
            }
            (run / "summary.json").write_text(json.dumps(summary, default=str), encoding="utf-8")
            with (run / "decisions.csv").open(newline="", encoding="utf-8") as stream:
                original_decisions = list(csv.DictReader(stream))
            prepared = prepare_plot_data(adapter.load_plot_data(batch, run))
            self.assertEqual(len(prepared["bars"]), 127)
            self.assertEqual(len(prepared["trades"]), 7)
            self.assertEqual((prepared["bars"][0]["date"], prepared["bars"][-1]["date"]), ("2026-05-29", "2026-11-27"))
            self.assertEqual(prepared["meta"]["parameters"]["short_window"], 5)
            self.assertEqual(prepared["meta"]["parameters"]["long_window"], 20)
            self.assertEqual(prepared["meta"]["input_sha256"], hashlib.sha256((batch / "bars.csv").read_bytes()).hexdigest())
            self.assertEqual(prepared["daily"][-1]["equity"], "50178.5450")
            for actual, original in zip(prepared["decisions"], original_decisions):
                self.assertEqual(actual["date"], original["date"])
                for field in ("short_ma", "long_ma", "prev_short_ma", "prev_long_ma"):
                    self.assertEqual(actual[field], original[field] or None)
            self.assertIsNone(prepared["decisions"][18]["long_ma"])
            self.assertIsNotNone(prepared["decisions"][19]["long_ma"])
            self.assertFalse(prepared["decisions"][19]["ready"])
            self.assertTrue(prepared["decisions"][20]["ready"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
