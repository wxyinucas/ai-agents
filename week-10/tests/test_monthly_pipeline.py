"""Independent calendar, accounting and W9 input-adapter checks."""

from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest


WEEK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEEK))

from monthly_toy import calendar_for_months, read_w9_batch, run_monthly_backtest
from tests.test_monthly_toy import NYSE_Q1_2025


class MonthlyPipelineChecks(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((WEEK / "config.json").read_text(encoding="utf-8"))
        self.bars = json.loads((WEEK / "fixtures/monthly-toy.json").read_text(encoding="utf-8"))["bars"]

    def test_installed_calendar_matches_frozen_independent_sessions(self):
        calendar = calendar_for_months("2025-01-10", "2025-03-13", "NYSE")
        self.assertEqual(calendar["session_dates"], NYSE_Q1_2025)
        self.assertEqual(calendar["start_date"], "2025-01-01")
        self.assertEqual(calendar["end_date"], "2025-03-31")
        self.assertEqual(calendar["timezone"], "America/New_York")
        self.assertTrue(calendar["version"])

    def test_monthly_trades_and_final_assets_match_manual_answers(self):
        before = deepcopy((self.bars, self.config))
        result = run_monthly_backtest(self.bars, self.config)
        self.assertEqual([(t["date"], t["side"], t["shares"], t["price"], t["cash_after"]) for t in result["trades"]], [
            ("2025-01-02", "buy", 10, Decimal(100), Decimal(49000)),
            ("2025-01-15", "sell", 10, Decimal(110), Decimal(50100)),
            ("2025-02-03", "buy", 10, Decimal(120), Decimal(48900)),
            ("2025-02-14", "sell", 10, Decimal(115), Decimal(50050)),
            ("2025-03-03", "buy", 10, Decimal(80), Decimal(49250)),
            ("2025-03-14", "sell", 10, Decimal(95), Decimal(50200)),
        ])
        self.assertEqual(result["summary"], {
            "initial_cash": Decimal(50000), "final_cash": Decimal(50200),
            "final_position": 0, "final_equity": Decimal(50200),
            "pnl": Decimal(200), "trade_count": 6,
        })
        self.assertEqual([r["date"] for r in result["daily"]], NYSE_Q1_2025)
        self.assertEqual((self.bars, self.config), before)

    def test_partial_first_and_last_months_are_skipped_before_any_buy(self):
        bars = [b for b in self.bars if "2025-01-10" <= b["date"] <= "2025-03-13"]
        result = run_monthly_backtest(bars, self.config)
        self.assertEqual([p["status"] for p in result["plan"]], ["skipped", "ready", "skipped"])
        self.assertEqual([(t["date"], t["side"]) for t in result["trades"]], [
            ("2025-02-03", "buy"), ("2025-02-14", "sell"),
        ])
        self.assertEqual(result["summary"]["final_equity"], Decimal(49950))

    def test_missing_month_end_does_not_discard_a_completed_cycle(self):
        bars = [b for b in self.bars if b["date"] <= "2025-01-15"]
        result = run_monthly_backtest(bars, self.config)
        self.assertEqual(result["plan"][0]["status"], "ready")
        self.assertEqual(result["summary"]["final_equity"], Decimal(50100))

    def test_nontrading_bar_dates_are_not_silently_filtered(self):
        bars = [{"date": "2025-01-01", "high": 102, "low": 98, "close": 100}] + self.bars
        with self.assertRaisesRegex(ValueError, "not a calendar session"):
            run_monthly_backtest(bars, self.config)

    def _write_batch(self, folder, rows, **metadata):
        (folder / "metadata.json").write_text(json.dumps({"source": "fixture", **metadata}), encoding="utf-8")
        (folder / "bars.csv").write_text("time,high,low,close\n" + "\n".join(rows) + "\n", encoding="utf-8")

    def test_w9_timestamp_conversion_uses_exchange_timezone_including_dst(self):
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            self._write_batch(folder, [
                "2025-01-03T01:00:00Z,102,98,100",
                "2025-01-16T01:00:00Z,112,108,110",
                "2025-03-04T00:30:00Z,82,78,80",
                "2025-03-15T00:30:00Z,97,93,95",
            ])
            bars, metadata = read_w9_batch(folder, "NYSE")
            self.assertEqual([b["date"] for b in bars], ["2025-01-02", "2025-01-15", "2025-03-03", "2025-03-14"])
            result = run_monthly_backtest(bars, self.config)
            self.assertEqual(result["summary"]["pnl"], Decimal(250))
            self.assertEqual(metadata["source"], "fixture")

    def test_w9_naive_timestamps_and_same_local_day_duplicates_are_rejected(self):
        cases = [
            ["2025-01-02T05:00:00,102,98,100"],
            ["2025-01-02T05:00:00Z,102,98,100", "2025-01-02T20:00:00Z,102,98,100"],
        ]
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            for rows in cases:
                with self.subTest(rows=rows):
                    self._write_batch(folder, rows)
                    with self.assertRaises(ValueError):
                        read_w9_batch(folder, "NYSE")


if __name__ == "__main__":
    unittest.main(verbosity=2)
