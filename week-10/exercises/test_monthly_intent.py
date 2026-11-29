"""Starting exercise: this ordinary month does NOT distinguish the two rules.

Edit the input and literal expected dates to expose the given faulty selector.
Run through check_monthly_toy.py --test-file, which injects self.select_dates.
"""

import unittest


class StudentDateChecks(unittest.TestCase):
    def test_my_monthly_date_expectation(self):
        # Complete SYNTHETIC calendar: only these three days trade this month.
        # This is not a partial NYSE/NASDAQ schedule.
        sessions = ["2025-01-02", "2025-01-15", "2025-01-31"]
        available = list(sessions)
        # Independent reasoning: the first session is 02; 15 itself trades.
        expected = ("2025-01-02", "2025-01-15")

        plans = self.select_dates(sessions, available)
        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0]["status"], "ready")
        self.assertEqual((plans[0]["buy_date"], plans[0]["sell_date"]), expected)


if __name__ == "__main__":
    raise SystemExit("Run via week-10/check_monthly_toy.py --test-file <this file>")
