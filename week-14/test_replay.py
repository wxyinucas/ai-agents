"""在仓库根目录运行 uv run --project week-14 --locked python week-14/test_replay.py。"""

import json
from pathlib import Path
import sys
import unittest

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "week-13"))

from breakout import channel_signal
from replay import collect_decisions, drawdown_pct, replay, schedule, worst_drawdown

CONFIG = json.loads((ROOT / "week-10/config.json").read_text(encoding="utf-8"))


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.bars = pd.DataFrame(
            {"high": [11, 15, 14], "low": [9, 11, 10], "close": [10, 14, 12]},
            index=["2026-07-02", "2026-07-06", "2026-07-07"],
        )
        self.calls = pd.Series(["buy", "sell", "buy"], index=self.bars.index)

    def test_only_previous_decision_executes(self):
        # 第一天空仓，次日买 10 股，每股 13，末日以 12 卖出。最后一个 buy 留待以后。
        actual = replay(self.bars, self.calls, CONFIG)
        self.assertEqual(actual.action.tolist(), ["hold", "buy", "sell"])
        self.assertEqual(actual.position.tolist(), [0, 10, 0])
        self.assertEqual(actual.equity.tolist(), [50000, 50010, 49990])
        self.assertEqual(actual.fill.iloc[1], 13)
        self.assertEqual(actual.decision.iloc[-1], "buy")
        self.assertTrue(pd.isna(actual.fill.iloc[0]))

    def test_extra_buy_does_not_double_position(self):
        plan = pd.Series(["buy", "buy", "hold"], index=self.bars.index)
        book = replay(self.bars, plan, CONFIG)
        self.assertEqual(book.position.tolist(), [0, 10, 10])
        self.assertEqual(book.status.iloc[-1], "already_holding")
        self.assertEqual(book.executed_shares.sum(), 10)

    def test_missing_or_wrongly_aligned_signal_is_rejected(self):
        for plan in [self.calls.iloc[::-1], self.calls.iloc[1:], self.calls.replace("buy", "oops")]:
            with self.assertRaises(ValueError):
                replay(self.bars, plan, CONFIG)

    def test_only_supplied_history_is_visible(self):
        seen = []
        def decide(history):
            seen.append(history.copy())
            return "hold"
        collect_decisions(self.bars, decide)
        self.assertEqual(seen, [[10], [10, 14], [10, 14, 12]])
        seen.clear()
        collect_decisions(self.bars, decide, "bars")
        self.assertEqual(seen[0], [{"high": 11, "low": 9, "close": 10}])
        self.assertEqual([len(part) for part in seen], [1, 2, 3])

    def test_a_later_peak_cannot_change_an_earlier_drawdown(self):
        path = pd.Series([100, 120, 90, 110, 150])
        self.assertEqual(drawdown_pct(path).iloc[2], -25)
        self.assertEqual(worst_drawdown(path), dict(peak=1, trough=2, recovery=4, loss=30, depth_pct=25))
        self.assertIsNone(worst_drawdown(path.iloc[:-1])["recovery"])
        self.assertIsNone(worst_drawdown(pd.Series([100, 100, 102]))["trough"])

    def test_w13_example(self):
        bars = pd.read_csv(ROOT / "data/aapl-us-2026-05-29_2026-11-29/bars.csv")
        bars.index = pd.to_datetime(bars.time, utc=True).dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")
        signals = collect_decisions(bars, channel_signal)
        book = replay(bars, signals, CONFIG)
        self.assertEqual((signals == "buy").sum(), 41)
        self.assertEqual((schedule(signals) == "buy").sum(), 40)
        self.assertEqual((book.executed_shares > 0).sum(), 23)
        self.assertEqual(book.loc["2026-07-02", "equity"], 50051.85)
        self.assertEqual(book.equity.iloc[-1], 49833.91)
        self.assertEqual(worst_drawdown(book.equity)["trough"], "2026-11-06")
        self.assertEqual(book.position.iloc[-1], 10)
        once = pd.Series("hold", index=bars.index)
        once.loc["2026-06-05"] = "buy"
        baseline = replay(bars, once, CONFIG)
        self.assertEqual(baseline.equity.iloc[-1], 50492.55)
        gap = book.equity - baseline.equity
        self.assertAlmostEqual(gap.diff().loc["2026-07-31"], 0)
        self.assertAlmostEqual(gap.diff().loc["2026-07-24"], -113.60)


if __name__ == "__main__":
    unittest.main(verbosity=2)
