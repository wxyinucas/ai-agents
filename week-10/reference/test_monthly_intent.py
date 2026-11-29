"""Teacher's minimal counterexample, after the independent attempt.

One imaginary month has exactly three trading days. 13 is two natural days
from the 15th; 16 is one day away. Therefore sell on 16, even though it is later.
"""

import unittest


class StudentDateChecks(unittest.TestCase):
    def test_nearest_trading_day_may_follow_the_fifteenth(self):
        # Complete SYNTHETIC calendar, not a claimed real exchange schedule.
        sessions = ["2025-05-01", "2025-05-13", "2025-05-16"]
        available = list(sessions)
        expected = ("2025-05-01", "2025-05-16")

        plans = self.select_dates(sessions, available)
        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0]["status"], "ready")
        self.assertEqual((plans[0]["buy_date"], plans[0]["sell_date"]), expected)


if __name__ == "__main__":
    raise SystemExit("Run via week-10/check_monthly_toy.py --test-file <this file>")
