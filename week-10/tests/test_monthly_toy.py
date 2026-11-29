"""Independent known dates and small counterexamples for monthly selection.

Expected dates are literal answers, not results of the candidate selector.
The synthetic calendars below intentionally isolate nearest-day and tie rules;
they are not asserted to be actual exchange schedules.
"""

from copy import deepcopy
from pathlib import Path
import sys
import unittest


WEEK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEEK))

from monthly_toy import build_monthly_signals, select_monthly_dates


# Frozen NYSE sessions: January includes the January 9 closure and January 20
# holiday; February excludes February 17. These are inputs, not test answers.
# Sources: https://www.nyse.com/publicdocs/ICE_NYSE_2025_Yearly_Trading_Calendar.pdf
# January 9: https://ir.theice.com/press/news-details/2024/The-New-York-Stock-Exchange-Will-Close-Markets-on-January-9-to-Honor-the-Passing-of-Former-President-Jimmy-Carter-on-National-Day-of-Mourning/default.aspx
NYSE_Q1_2025 = (
    [f"2025-01-{day:02d}" for day in [
        2, 3, 6, 7, 8, 10, 13, 14, 15, 16, 17, 21, 22, 23, 24, 27, 28, 29, 30, 31,
    ]]
    + [f"2025-02-{day:02d}" for day in [
        3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 18, 19, 20, 21, 24, 25, 26, 27, 28,
    ]]
    + [f"2025-03-{day:02d}" for day in [
        3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 17, 18, 19, 20, 21, 24, 25, 26, 27, 28, 31,
    ]]
)


class MonthlyDateChecks(unittest.TestCase):
    """Substitute static callables to check another date-selection candidate."""

    select_dates = staticmethod(select_monthly_dates)
    make_signals = staticmethod(build_monthly_signals)

    def test_frozen_nyse_dates_match_independent_expected_answers(self):
        plans = self.select_dates(NYSE_Q1_2025, list(NYSE_Q1_2025))
        self.assertEqual(
            [(p["month"], p["buy_date"], p["sell_date"], p["status"]) for p in plans],
            [
                ("2025-01", "2025-01-02", "2025-01-15", "ready"),
                ("2025-02", "2025-02-03", "2025-02-14", "ready"),
                ("2025-03", "2025-03-03", "2025-03-14", "ready"),
            ],
        )

    def test_nearest_session_can_be_after_the_fifteenth(self):
        # Synthetic calendar: 13 is two days away, 16 only one day away.
        sessions = ["2025-05-01", "2025-05-13", "2025-05-16", "2025-05-30"]
        plans = self.select_dates(sessions, list(sessions))
        self.assertEqual(plans[0]["buy_date"], "2025-05-01")
        self.assertEqual(plans[0]["sell_date"], "2025-05-16")
        self.assertEqual(plans[0]["status"], "ready")

    def test_equal_calendar_distance_chooses_the_earlier_session(self):
        # Synthetic calendar: 14 and 16 are equally close to the 15th.
        sessions = ["2025-05-01", "2025-05-14", "2025-05-16", "2025-05-30"]
        plans = self.select_dates(sessions, list(sessions))
        self.assertEqual(plans[0]["sell_date"], "2025-05-14")
        self.assertEqual(plans[0]["status"], "ready")

    def test_midmonth_data_does_not_turn_its_first_row_into_month_start(self):
        january = [d for d in NYSE_Q1_2025 if d.startswith("2025-01")]
        available = [d for d in january if d >= "2025-01-10"]
        plans = self.select_dates(january, available)
        self.assertEqual(plans[0]["buy_date"], "2025-01-02")
        self.assertEqual(plans[0]["sell_date"], "2025-01-15")
        self.assertEqual(plans[0]["status"], "skipped")
        self.assertTrue(plans[0]["reason"])
        self.assertEqual(self.make_signals(plans), {})

    def test_missing_sell_bar_skips_instead_of_moving_the_sell_day(self):
        february = [d for d in NYSE_Q1_2025 if d.startswith("2025-02")]
        available = [d for d in february if d != "2025-02-14"]
        plans = self.select_dates(february, available)
        self.assertEqual(plans[0]["buy_date"], "2025-02-03")
        self.assertEqual(plans[0]["sell_date"], "2025-02-14")
        self.assertEqual(plans[0]["status"], "skipped")
        self.assertTrue(plans[0]["reason"])
        self.assertEqual(self.make_signals(plans), {})

    def test_data_ending_before_the_sell_day_does_not_open_a_partial_cycle(self):
        march = [d for d in NYSE_Q1_2025 if d.startswith("2025-03")]
        available = [d for d in march if d <= "2025-03-13"]
        plans = self.select_dates(march, available)
        self.assertEqual(plans[0]["sell_date"], "2025-03-14")
        self.assertEqual(plans[0]["status"], "skipped")
        self.assertTrue(plans[0]["reason"])
        self.assertEqual(self.make_signals(plans), {})

    def test_missing_unselected_bar_does_not_remove_a_covered_cycle(self):
        january = [d for d in NYSE_Q1_2025 if d.startswith("2025-01")]
        available = [d for d in january if d != "2025-01-03"]
        plans = self.select_dates(january, available)
        self.assertEqual(plans[0]["status"], "ready")
        self.assertEqual(self.make_signals(plans), {
            "2025-01-02": "buy", "2025-01-15": "sell",
        })

    def test_empty_price_coverage_gives_explained_skips_and_no_signals(self):
        plans = self.select_dates(NYSE_Q1_2025, [])
        self.assertEqual([p["month"] for p in plans], ["2025-01", "2025-02", "2025-03"])
        for plan in plans:
            with self.subTest(month=plan["month"]):
                self.assertEqual(plan["status"], "skipped")
                self.assertTrue(plan["reason"])
        self.assertEqual(self.make_signals(plans), {})

    def test_signals_use_only_ready_months_and_do_not_add_natural_days(self):
        # January has no buy bar, February is fully covered, March no sell bar.
        available = [d for d in NYSE_Q1_2025 if d not in {"2025-01-02", "2025-03-14"}]
        plans = self.select_dates(NYSE_Q1_2025, available)
        self.assertEqual([p["status"] for p in plans], ["skipped", "ready", "skipped"])
        self.assertEqual(self.make_signals(plans), {
            "2025-02-03": "buy", "2025-02-14": "sell",
        })

    def test_three_covered_months_create_exactly_the_six_agreed_signals(self):
        plans = self.select_dates(NYSE_Q1_2025, list(NYSE_Q1_2025))
        self.assertEqual(self.make_signals(plans), {
            "2025-01-02": "buy", "2025-01-15": "sell",
            "2025-02-03": "buy", "2025-02-14": "sell",
            "2025-03-03": "buy", "2025-03-14": "sell",
        })

    def test_inputs_are_not_rewritten_by_planning_or_signal_generation(self):
        sessions = list(NYSE_Q1_2025)
        available = list(NYSE_Q1_2025)
        original_inputs = deepcopy((sessions, available))
        plans = self.select_dates(sessions, available)
        self.assertEqual((sessions, available), original_inputs)
        original_plans = deepcopy(plans)
        self.make_signals(plans)
        self.assertEqual(plans, original_plans)

    def test_same_day_buy_and_sell_is_explained_not_silently_overwritten(self):
        # An extreme synthetic month cannot be expressed by one action per day.
        plans = self.select_dates(["2025-05-15"], ["2025-05-15"])
        self.assertEqual(plans[0]["status"], "skipped")
        self.assertTrue(plans[0]["reason"])
        self.assertEqual(self.make_signals(plans), {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
