"""W12 acceptance cases for the offline order reviewer."""

import json
from pathlib import Path
import sys
import unittest

WEEK_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEEK_DIR))

from order_review import read_evidence, review_order


def load_case(name: str) -> dict:
    return json.loads((WEEK_DIR / "fixtures" / f"{name}.json").read_text(encoding="utf-8"))


class OrderReviewTests(unittest.TestCase):
    def test_same_status_can_mean_zero_or_five_thousand_shares(self):
        no_fills = review_order(read_evidence(load_case("canceled_no_fills")))
        partial = review_order(read_evidence(load_case("canceled_partial")))
        self.assertEqual(no_fills["order_status"], "Canceled")
        self.assertEqual(partial["order_status"], "Canceled")
        self.assertEqual(no_fills["check"], "matched")
        self.assertEqual(partial["check"], "matched")
        self.assertEqual(no_fills["confirmed_filled_shares"], 0)
        self.assertEqual(partial["confirmed_filled_shares"], 5000)
        self.assertTrue(no_fills["can_close"])
        self.assertTrue(partial["can_close"])

    def test_missing_executions_cannot_confirm_zero(self):
        payload = load_case("missing_executions")
        self.assertEqual(payload["order"]["executed_quantity"], "0")
        outcome = review_order(read_evidence(payload))
        self.assertEqual(outcome["check"], "missing_executions")
        self.assertIsNone(outcome["confirmed_filled_shares"])
        self.assertIsNone(outcome["evidence_consistent"])
        self.assertTrue(outcome["order_finished"])
        self.assertFalse(outcome["can_close"])

    def test_an_omitted_execution_field_counts_as_missing(self):
        payload = load_case("missing_executions")
        del payload["executions"]
        outcome = review_order(read_evidence(payload))
        self.assertEqual(outcome["check"], "missing_executions")
        self.assertIsNone(outcome["confirmed_filled_shares"])

    def test_conflicting_quantities_must_be_checked_again(self):
        payload = load_case("canceled_partial")
        payload["executions"][1]["quantity"] = "1000"
        outcome = review_order(read_evidence(payload))
        self.assertEqual(outcome["reported_filled_shares"], 5000)
        self.assertEqual(outcome["detail_filled_shares"], 4000)
        self.assertEqual(outcome["check"], "quantity_conflict")
        self.assertIsNone(outcome["confirmed_filled_shares"])
        self.assertIs(outcome["evidence_consistent"], False)
        self.assertTrue(outcome["order_finished"])
        self.assertFalse(outcome["can_close"])

    def test_matching_totals_cannot_exceed_the_order_quantity(self):
        payload = load_case("canceled_partial")
        payload["order"]["quantity"] = "4000"
        outcome = review_order(read_evidence(payload))
        self.assertEqual(outcome["check"], "quantity_conflict")
        self.assertIsNone(outcome["confirmed_filled_shares"])

    def test_executions_are_matched_by_order_id(self):
        payload = load_case("canceled_partial")
        payload["executions"].append({"order_id": "another", "quantity": "1000", "price": "5.830"})
        outcome = review_order(read_evidence(payload))
        self.assertEqual(outcome["check"], "matched")
        self.assertEqual(outcome["confirmed_filled_shares"], 5000)

    def test_same_order_before_and_after_cancel_confirmation(self):
        snapshots = load_case("order_history")["W12-B"]
        pending, final = snapshots["Q1"], snapshots["Q2"]
        before = review_order(read_evidence(pending))
        after = review_order(read_evidence(final))
        self.assertEqual(before["order_id"], after["order_id"])
        self.assertTrue(before["evidence_consistent"])
        self.assertEqual(before["confirmed_filled_shares"], 5000)
        self.assertIs(before["order_finished"], False)
        self.assertFalse(before["can_close"])
        self.assertTrue(after["evidence_consistent"])
        self.assertEqual(after["confirmed_filled_shares"], 6000)
        self.assertTrue(after["order_finished"])
        self.assertTrue(after["can_close"])

    def test_new_or_unknown_order_cannot_close_even_if_zero_is_verified(self):
        payload = load_case("canceled_no_fills")
        for status, finished in [("New", False), ("Unknown", None), ("FutureStatus", None)]:
            with self.subTest(status=status):
                payload["order"]["status"] = status
                result = review_order(read_evidence(payload))
                self.assertEqual(result["confirmed_filled_shares"], 0)
                self.assertIs(result["order_finished"], finished)
                self.assertFalse(result["can_close"])

    def test_filled_requires_the_whole_order(self):
        payload = load_case("canceled_partial")
        payload["order"]["status"] = "Filled"
        short = review_order(read_evidence(payload))
        self.assertEqual(short["check"], "quantity_conflict")
        self.assertIsNone(short["confirmed_filled_shares"])
        self.assertTrue(short["order_finished"])
        self.assertFalse(short["can_close"])

        payload["order"]["quantity"] = "5000"
        complete = review_order(read_evidence(payload))
        self.assertEqual(complete["confirmed_filled_shares"], 5000)
        self.assertTrue(complete["can_close"])


if __name__ == "__main__":
    unittest.main()
