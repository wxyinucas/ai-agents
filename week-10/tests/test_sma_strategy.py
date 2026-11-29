"""Independent SMA examples: literal means, crossovers and account outcomes.

Small 2/3 windows keep the answers hand-checkable. No test generates its
expected signal by calling another implementation of the crossover rule.
"""

from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import sys
import unittest


WEEK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEEK))

from monthly_toy import read_w9_batch
from sma_strategy import calculate_sma, generate_sma_decisions, run_sma_backtest


D = Decimal


def example_bars(closes):
    """Synthetic labels and zero-spread bars; no real exchange is implied."""
    first = date(2025, 1, 1)
    return [
        {"date": (first + timedelta(days=index)).isoformat(), "high": close, "low": close, "close": close}
        for index, close in enumerate(closes)
    ]


def account(initial_cash=50):
    return {"initial_cash": initial_cash, "planned_shares": 10, "fee_rate": 0,
            "valuation_price": "close", "liquidate_at_end": False}


class SmaStrategyChecks(unittest.TestCase):
    moving_average = staticmethod(calculate_sma)
    decide = staticmethod(generate_sma_decisions)
    backtest = staticmethod(run_sma_backtest)

    def test_trailing_average_uses_the_full_window_including_today(self):
        self.assertEqual(self.moving_average([1, 2, 3, 6, 9], 3), [
            None, None, D(2), D(11) / D(3), D(6),
        ])
        self.assertEqual(self.moving_average(["0.1", "0.2", "0.3"], 2), [
            None, D("0.15"), D("0.25"),
        ])

    def test_warmup_requires_previous_and_current_full_windows(self):
        rows = self.decide(example_bars([1, 2, 3, 4]), 2, 3)
        self.assertEqual([r["short_ma"] for r in rows], [None, D("1.5"), D("2.5"), D("3.5")])
        self.assertEqual([r["long_ma"] for r in rows], [None, None, D(2), D(3)])
        self.assertEqual([r["ready"] for r in rows], [False, False, False, True])
        self.assertEqual(rows[2]["prev_short_ma"], D("1.5"))
        self.assertIsNone(rows[2]["prev_long_ma"])
        self.assertEqual(rows[3]["prev_short_ma"], D("2.5"))
        self.assertEqual(rows[3]["prev_long_ma"], D(2))
        # Already being above when warmup finishes is not an upward crossing.
        self.assertEqual([r["signal"] for r in rows], ["hold"] * 4)
        self.assertFalse(any(r["cross_up"] or r["cross_down"] for r in rows))

    def test_hand_calculated_upward_and_downward_crossings(self):
        rows = self.decide(example_bars([3, 2, 1, 4, 5, 2, 1]), 2, 3)
        self.assertEqual([r["signal"] for r in rows], ["hold", "hold", "hold", "buy", "hold", "sell", "hold"])
        self.assertEqual([r["date"] for r in rows if r["cross_up"]], ["2025-01-04"])
        self.assertEqual([r["date"] for r in rows if r["cross_down"]], ["2025-01-06"])
        self.assertEqual((rows[3]["prev_short_ma"], rows[3]["prev_long_ma"]), (D("1.5"), D(2)))
        self.assertEqual((rows[3]["short_ma"], rows[3]["long_ma"]), (D("2.5"), D(7) / D(3)))
        self.assertEqual((rows[5]["prev_short_ma"], rows[5]["prev_long_ma"]), (D("4.5"), D(10) / D(3)))
        self.assertEqual((rows[5]["short_ma"], rows[5]["long_ma"]), (D("3.5"), D(11) / D(3)))

    def test_previous_equality_allows_a_strict_crossing_in_either_direction(self):
        for closes, signal, field in [
            ([2, 2, 2, 4], "buy", "cross_up"),
            ([2, 2, 2, 1], "sell", "cross_down"),
        ]:
            with self.subTest(closes=closes):
                last = self.decide(example_bars(closes), 2, 3)[-1]
                self.assertEqual((last["prev_short_ma"], last["prev_long_ma"]), (D(2), D(2)))
                self.assertTrue(last[field])
                self.assertEqual(last["signal"], signal)

    def test_current_equality_does_not_trigger_either_crossing(self):
        for closes in ([3, 2, 1, 3], [1, 2, 3, 1]):
            with self.subTest(closes=closes):
                last = self.decide(example_bars(closes), 2, 3)[-1]
                self.assertTrue(last["ready"])
                self.assertEqual((last["short_ma"], last["long_ma"]), (D(2), D(2)))
                self.assertFalse(last["cross_up"])
                self.assertFalse(last["cross_down"])
                self.assertEqual(last["signal"], "hold")

    def test_constant_prices_do_not_create_trades(self):
        result = self.backtest(example_bars([2, 2, 2, 2, 2, 2]), account(), 2, 3)
        self.assertEqual(result["trades"], [])
        self.assertTrue(all(r["signal"] == "hold" for r in result["decisions"]))
        self.assertEqual(result["summary"]["final_equity"], D(50))

    def test_account_outcome_matches_the_two_hand_calculated_transactions(self):
        result = self.backtest(example_bars([3, 2, 1, 4, 5, 2, 1]), account(), 2, 3)
        self.assertEqual([(r["date"], r["side"], r["shares"], r["price"], r["cash_after"]) for r in result["trades"]], [
            ("2025-01-04", "buy", 10, D(4), D(10)),
            ("2025-01-06", "sell", 10, D(2), D(30)),
        ])
        self.assertEqual([r["cash"] for r in result["daily"]], [D(50), D(50), D(50), D(10), D(10), D(30), D(30)])
        self.assertEqual([r["position"] for r in result["daily"]], [0, 0, 0, 10, 10, 0, 0])
        self.assertEqual([r["equity"] for r in result["daily"]], [D(50), D(50), D(50), D(50), D(60), D(30), D(30)])
        self.assertEqual(result["summary"], {
            "initial_cash": D(50), "final_cash": D(30), "final_position": 0,
            "final_equity": D(30), "pnl": D(-20), "trade_count": 2,
        })
        # Stored decisions must carry the real account result for that date.
        buy = result["decisions"][3]
        self.assertEqual((buy["position_before"], buy["position"], buy["executed_shares"]), (0, 10, 10))
        self.assertEqual((buy["short_ma"], buy["long_ma"], buy["equity"]), (D("2.5"), D(7) / D(3), D(50)))

    def test_low_cash_reduces_shares_and_final_position_is_not_forced_closed(self):
        result = self.backtest(example_bars([3, 2, 1, 4, 5]), account(6), 2, 3)
        self.assertEqual(len(result["trades"]), 1)
        self.assertEqual((result["trades"][0]["side"], result["trades"][0]["shares"]), ("buy", 1))
        self.assertEqual(result["decisions"][3]["status"], "reduced_for_cash")
        self.assertEqual(result["decisions"][3]["executed_shares"], 1)
        self.assertEqual(result["summary"], {
            "initial_cash": D(6), "final_cash": D(2), "final_position": 1,
            "final_equity": D(7), "pnl": D(1), "trade_count": 1,
        })

    def test_downward_signal_when_flat_does_not_create_a_short_position(self):
        result = self.backtest(example_bars([2, 2, 2, 1]), account(), 2, 3)
        self.assertTrue(result["decisions"][-1]["cross_down"])
        self.assertEqual(result["decisions"][-1]["signal"], "sell")
        self.assertEqual(result["decisions"][-1]["status"], "no_position")
        self.assertEqual(result["trades"], [])
        self.assertEqual(result["summary"]["final_position"], 0)
        self.assertEqual(result["summary"]["final_equity"], D(50))

    def test_appending_or_changing_future_prices_cannot_rewrite_past_decisions(self):
        bars = example_bars([3, 2, 1, 4, 5, 2, 1])
        original = self.decide(bars, 2, 3)
        extended = self.decide(example_bars([3, 2, 1, 4, 5, 2, 1, 999, 1]), 2, 3)
        self.assertEqual(extended[:7], original)
        changed = self.decide(example_bars([3, 2, 1, 4, 5, 2, 999]), 2, 3)
        self.assertEqual(changed[:6], original[:6])

    def test_inputs_and_separate_runs_remain_independent(self):
        bars = example_bars([3, 2, 1, 4, 5, 2, 1])
        config = account()
        before = deepcopy((bars, config))
        self.decide(bars, 2, 3)
        first = self.backtest(bars, config, 2, 3)
        second = self.backtest(bars, config, 2, 3)
        self.assertEqual(first, second)
        self.assertEqual((bars, config), before)

    def test_invalid_window_pairs_are_rejected(self):
        for short, long in [(0, 3), (-1, 3), (2, 0), (2, 2), (3, 2), (True, 3), (2, False), (2.0, 3), (2, 3.0)]:
            with self.subTest(short=short, long=long):
                with self.assertRaises(ValueError):
                    self.decide(example_bars([1, 2, 3, 4]), short, long)

    def test_empty_and_incomplete_inputs_do_not_invent_means_or_signals(self):
        self.assertEqual(self.moving_average([], 3), [])
        self.assertEqual(self.moving_average([1, 2], 3), [None, None])
        self.assertEqual(self.decide([], 2, 3), [])
        rows = self.decide(example_bars([1, 2]), 2, 3)
        self.assertEqual([r["signal"] for r in rows], ["hold", "hold"])

    def test_default_windows_match_independently_frozen_aapl_crossing_dates(self):
        batch = WEEK.parent / "data/aapl-us-2026-05-29_2026-11-29"
        bars, _ = read_w9_batch(batch, "NASDAQ")
        rows = self.decide(bars)
        self.assertEqual([r["date"] for r in rows if r["cross_up"]], [
            "2026-07-06", "2026-08-25", "2026-10-08", "2026-11-10",
        ])
        self.assertEqual([r["date"] for r in rows if r["cross_down"]], [
            "2026-08-04", "2026-10-05", "2026-11-03",
        ])
        self.assertFalse(any(r["ready"] for r in rows[:20]))
        self.assertTrue(rows[20]["ready"])
        self.assertEqual(rows[20]["date"], "2026-06-29")


if __name__ == "__main__":
    unittest.main(verbosity=2)
