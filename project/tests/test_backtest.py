"""Known answers and invariants for the daily accounting contract.

The expected amounts below are hand-calculated constants. The tests do not
generate their answers with the candidate engine or duplicate its replay loop.
"""

from copy import deepcopy
from decimal import Decimal
import unittest

from project.backtest import run_backtest


D = Decimal


def account_config(initial_cash=1000, planned_shares=3, **changes):
    config = {
        "initial_cash": initial_cash,
        "planned_shares": planned_shares,
        "fee_rate": 0,
        "valuation_price": "close",
        "liquidate_at_end": False,
    }
    config.update(changes)
    return config


def round_trip_bars():
    # Fill prices are 100 and 110. Closing valuations deliberately differ.
    return [
        {"date": "2025-01-02", "high": 102, "low": 98, "close": 101},
        {"date": "2025-01-03", "high": 106, "low": 104, "close": 105},
        {"date": "2025-01-15", "high": 112, "low": 108, "close": 109},
    ]


class BacktestChecks(unittest.TestCase):
    """Use a different static engine callable to check another implementation."""

    engine = staticmethod(run_backtest)

    def test_round_trip_uses_midpoint_fills_and_close_valuation(self):
        result = self.engine(
            round_trip_bars(),
            {"2025-01-02": "buy", "2025-01-15": "sell"},
            account_config(),
        )
        self.assertEqual([r["cash"] for r in result["daily"]], [D(700), D(700), D(1030)])
        self.assertEqual([r["position"] for r in result["daily"]], [3, 3, 0])
        self.assertEqual([r["market_value"] for r in result["daily"]], [D(303), D(315), D(0)])
        self.assertEqual([r["equity"] for r in result["daily"]], [D(1003), D(1015), D(1030)])
        self.assertEqual([r["pnl"] for r in result["daily"]], [D(3), D(15), D(30)])
        self.assertEqual([r["status"] for r in result["daily"]], ["filled", "hold", "filled"])
        self.assertEqual(result["trades"], [
            {"date": "2025-01-02", "side": "buy", "shares": 3, "price": D(100),
             "fee": D(0), "cash_before": D(1000), "cash_after": D(700),
             "position_before": 0, "position_after": 3},
            {"date": "2025-01-15", "side": "sell", "shares": 3, "price": D(110),
             "fee": D(0), "cash_before": D(700), "cash_after": D(1030),
             "position_before": 3, "position_after": 0},
        ])
        self.assertEqual(result["summary"], {
            "initial_cash": D(1000), "final_cash": D(1030), "final_position": 0,
            "final_equity": D(1030), "pnl": D(30), "trade_count": 2,
        })

    def test_unrealized_loss_is_in_equity_without_forced_sale(self):
        bars = [
            {"date": "2025-01-02", "high": 110, "low": 90, "close": 100},
            {"date": "2025-01-03", "high": 90, "low": 70, "close": 80},
        ]
        result = self.engine(bars, {"2025-01-02": "buy"}, account_config())
        self.assertEqual(result["summary"]["final_cash"], D(700))
        self.assertEqual(result["summary"]["final_position"], 3)
        self.assertEqual(result["summary"]["final_equity"], D(940))
        self.assertEqual(result["summary"]["pnl"], D(-60))
        self.assertEqual([t["side"] for t in result["trades"]], ["buy"])

    def test_partial_purchase_and_sale_use_actual_shares(self):
        bars = [
            {"date": "2025-01-02", "high": 102, "low": 98, "close": 100},
            {"date": "2025-01-03", "high": 92, "low": 88, "close": 90},
        ]
        result = self.engine(
            bars, {"2025-01-02": "buy", "2025-01-03": "sell"}, account_config(250, 3),
        )
        self.assertEqual([t["shares"] for t in result["trades"]], [2, 2])
        self.assertEqual(result["daily"][0]["requested_shares"], 3)
        self.assertEqual(result["daily"][0]["executed_shares"], 2)
        self.assertEqual(result["daily"][0]["status"], "reduced_for_cash")
        self.assertEqual(result["daily"][0]["cash"], D(50))
        self.assertEqual(result["summary"]["final_cash"], D(230))
        self.assertEqual(result["summary"]["final_position"], 0)
        self.assertEqual(result["summary"]["pnl"], D(-20))

    def test_cannot_afford_one_share_does_not_create_a_trade(self):
        bars = [{"date": "2025-01-02", "high": 100, "low": 100, "close": 100}]
        for cash in ["99.9", "0"]:
            with self.subTest(cash=cash):
                result = self.engine(bars, {"2025-01-02": "buy"}, account_config(cash))
                self.assertEqual(result["trades"], [])
                self.assertEqual(result["daily"][0]["executed_shares"], 0)
                self.assertEqual(result["daily"][0]["status"], "insufficient_cash")
                self.assertEqual(result["summary"]["final_position"], 0)
                self.assertEqual(result["summary"]["final_equity"], D(cash))

    def test_repeated_buy_and_empty_sell_do_not_change_the_position(self):
        bars = [
            {"date": f"2025-01-0{day}", "high": 100, "low": 100, "close": 100}
            for day in [2, 3, 4, 5]
        ]
        result = self.engine(
            bars,
            {"2025-01-02": "buy", "2025-01-03": "buy", "2025-01-04": "sell", "2025-01-05": "sell"},
            account_config(),
        )
        self.assertEqual([r["position"] for r in result["daily"]], [3, 3, 0, 0])
        self.assertEqual([r["cash"] for r in result["daily"]], [D(700), D(700), D(1000), D(1000)])
        self.assertEqual([r["status"] for r in result["daily"]], ["filled", "already_holding", "filled", "no_position"])
        self.assertEqual(result["summary"]["trade_count"], 2)

    def test_decimal_exact_cash_buys_all_three_shares(self):
        bars = [{"date": "2025-01-02", "high": "0.1", "low": "0.1", "close": "0.1"}]
        result = self.engine(bars, {"2025-01-02": "buy"}, account_config("0.3", 3))
        self.assertEqual(result["trades"][0]["shares"], 3)
        self.assertEqual(result["summary"]["final_cash"], D(0))
        self.assertEqual(result["summary"]["final_equity"], D("0.3"))

    def test_no_signals_preserves_cash_and_has_a_row_for_every_bar(self):
        result = self.engine(round_trip_bars(), {}, account_config())
        self.assertEqual(result["trades"], [])
        self.assertEqual(len(result["daily"]), 3)
        self.assertEqual([r["signal"] for r in result["daily"]], ["hold"] * 3)
        self.assertEqual([r["equity"] for r in result["daily"]], [D(1000)] * 3)

    def test_empty_data_has_no_trades_or_daily_rows(self):
        result = self.engine([], {}, account_config())
        self.assertEqual(result["trades"], [])
        self.assertEqual(result["daily"], [])
        self.assertEqual(result["summary"], {
            "initial_cash": D(1000), "final_cash": D(1000), "final_position": 0,
            "final_equity": D(1000), "pnl": D(0), "trade_count": 0,
        })

    def test_inputs_and_separate_runs_are_independent(self):
        bars = round_trip_bars()
        signals = {"2025-01-02": "buy", "2025-01-15": "sell"}
        config = account_config()
        original = deepcopy((bars, signals, config))
        first = self.engine(bars, signals, config)
        second = self.engine(bars, signals, config)
        self.assertEqual(first, second)
        self.assertEqual((bars, signals, config), original)
        first["daily"][0]["cash"] = D(0)
        third = self.engine(bars, signals, config)
        self.assertEqual(third["daily"][0]["cash"], D(700))

    def test_appended_bars_do_not_rewrite_earlier_account_records(self):
        bars = round_trip_bars()
        before = self.engine(bars[:2], {"2025-01-02": "buy"}, account_config())
        after = self.engine(bars, {"2025-01-02": "buy", "2025-01-15": "sell"}, account_config())
        self.assertEqual(after["daily"][:2], before["daily"])
        self.assertEqual(after["trades"][:1], before["trades"])

    def test_every_snapshot_obeys_account_identities(self):
        result = self.engine(
            round_trip_bars(), {"2025-01-02": "buy", "2025-01-15": "sell"}, account_config(),
        )
        for row in result["daily"]:
            with self.subTest(date=row["date"]):
                self.assertIsInstance(row["cash"], D)
                self.assertIsInstance(row["equity"], D)
                self.assertEqual(row["market_value"], row["position"] * row["close"])
                self.assertEqual(row["equity"], row["cash"] + row["market_value"])
                self.assertEqual(row["pnl"], row["equity"] - D(1000))
                self.assertGreaterEqual(row["cash"], 0)
                self.assertIsInstance(row["position"], int)
                self.assertGreaterEqual(row["position"], 0)

    def test_invalid_prices_are_rejected(self):
        for change in [
            {"high": "NaN"}, {"low": "Infinity"}, {"close": 0}, {"low": -1},
            {"high": 90, "low": 100, "close": 95}, {"close": 200},
        ]:
            with self.subTest(change=change):
                bar = {"date": "2025-01-02", "high": 102, "low": 98, "close": 100}
                bar.update(change)
                with self.assertRaises(ValueError):
                    self.engine([bar], {}, account_config())

    def test_duplicate_and_out_of_order_dates_are_rejected(self):
        bars = round_trip_bars()
        for invalid in [[bars[0], dict(bars[0])], [bars[1], bars[0]]]:
            with self.subTest(dates=[r["date"] for r in invalid]):
                with self.assertRaises(ValueError):
                    self.engine(invalid, {}, account_config())

    def test_invalid_or_unmatched_signals_are_rejected(self):
        for signals in [{"2025-01-02": "purchase"}, {"2025-02-01": "buy"}]:
            with self.subTest(signals=signals):
                with self.assertRaises(ValueError):
                    self.engine(round_trip_bars(), signals, account_config())

    def test_invalid_account_values_are_rejected(self):
        for changes in [
            {"initial_cash": -1}, {"initial_cash": "NaN"},
            {"planned_shares": 0}, {"planned_shares": -1},
            {"planned_shares": 1.5}, {"planned_shares": True},
        ]:
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    self.engine([], {}, account_config(**changes))

    def test_unsupported_account_models_are_not_silently_ignored(self):
        for changes in [
            {"fee_rate": "0.01"}, {"valuation_price": "high"}, {"liquidate_at_end": True},
        ]:
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    self.engine([], {}, account_config(**changes))


if __name__ == "__main__":
    unittest.main(verbosity=2)
