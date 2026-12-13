"""Offline tests for a pair of SDK reads. No credentials or network."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paper_demo import DemoStop, HK, SYMBOL, inspect_order


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 3, 14, 30, tzinfo=HK)
        clock = patch("paper_demo.datetime", wraps=datetime)
        clock.start().now.return_value = self.now
        self.addCleanup(clock.stop)
        self.order_id = "private-order-number"
        self.trade = Mock(spec=["order_detail", "today_executions"])
        self.trade.order_detail.return_value = SimpleNamespace(
            order_id=self.order_id, symbol=SYMBOL, status="OrderStatus.PendingCancel",
            submitted_at=self.now - timedelta(minutes=10),
            quantity=Decimal("10000"), executed_quantity=Decimal("0"),
        )

    def fill(self, trade_id):
        return SimpleNamespace(
            order_id=self.order_id, trade_id=trade_id,
            trade_done_at=datetime(2026, 12, 3, 6, 29, tzinfo=UTC),
            quantity=Decimal("1000"), price=Decimal("5.830"),
        )

    def test_repeated_fill_is_recognizable_even_when_the_rows_move(self):
        a, b = self.fill("private-trade-A"), self.fill("private-trade-B")
        self.trade.today_executions.side_effect = [[a], [b, a]]
        self.trade.order_detail.return_value.executed_quantity = Decimal("1000")
        first = inspect_order(self.trade, self.order_id)
        self.trade.order_detail.return_value.executed_quantity = Decimal("2000")
        second = inspect_order(self.trade, self.order_id)
        self.assertEqual(first["order"]["order_id"], second["order"]["order_id"])
        self.assertEqual(first["executions"][0], second["executions"][1])
        new, old = second["executions"]
        self.assertNotEqual(new["trade_id"], old["trade_id"])
        self.assertNotIn("private-", json.dumps(second))
        self.assertEqual(new["order_id"], second["order"]["order_id"])
        self.assertEqual(second["captured_at"], self.now.isoformat())
        self.assertEqual(new["traded_at"], "2026-12-03T14:29:00+08:00")
        self.assertEqual((new["quantity"], new["price"]), ("1000", "5.830"))

    def test_orders_remain_distinguishable_even_without_fills(self):
        self.trade.today_executions.return_value = []
        first = inspect_order(self.trade, self.order_id)
        self.trade.order_detail.return_value.order_id = "another-order"
        second = inspect_order(self.trade, "another-order")
        self.assertEqual(first["executions"], [])
        self.assertNotEqual(first["order"]["order_id"], second["order"]["order_id"])

    def test_rejects_unknown_fill_identity_or_wrong_order(self):
        wrong = self.fill("private-trade")
        wrong.order_id = "another-order"
        for record in (self.fill(""), wrong):
            with self.subTest(record=record):
                self.trade.today_executions.return_value = [record]
                with self.assertRaises(DemoStop):
                    inspect_order(self.trade, self.order_id)


if __name__ == "__main__":
    unittest.main()
