import unittest
from datetime import date, timedelta

from helpers import fund, series  # noqa: F401

from rakuten_nisa import metrics
from rakuten_nisa.models import Fund, NavPoint


class TotalReturnTest(unittest.TestCase):
    def test_倍になったら100パーセント(self):
        points = [
            NavPoint(date(2025, 1, 1), 10_000.0),
            NavPoint(date(2026, 1, 1), 20_000.0),
        ]
        self.assertAlmostEqual(metrics.total_return(points, 12), 1.0, places=6)

    def test_期間に足りなければ計算しない(self):
        points = series(date(2026, 1, 1), 30, 0.001)
        self.assertIsNone(metrics.total_return(points, 12))

    def test_連休をまたいでも直前の値を起点にする(self):
        points = series(date(2025, 1, 1), 400, 0.0)
        # 年末年始のように数日抜けていても起点は見つかる
        thinned = [p for p in points if p.on.day not in (1, 2, 3)]
        self.assertIsNotNone(metrics.total_return(thinned, 12))

    def test_近くに点が無ければ古い値で代用しない(self):
        points = [
            NavPoint(date(2025, 1, 6), 10_000.0),
            NavPoint(date(2025, 8, 1), 11_000.0),
            NavPoint(date(2026, 1, 5), 12_000.0),
        ]
        # 6か月前は 2025-07-08 頃。最も近い過去の点は半年古い 2025-01-06 なので、
        # それを「6か月前の基準価額」として使うことはしない。
        self.assertIsNone(metrics.total_return(points, 6))
        # 起点の近くに点があれば計算する
        points = sorted(points + [NavPoint(date(2025, 7, 4), 11_000.0)], key=lambda p: p.on)
        self.assertAlmostEqual(metrics.total_return(points, 6), 12_000 / 11_000 - 1, places=6)


class RiskMetricsTest(unittest.TestCase):
    def test_一直線に上がる系列はドローダウンが0(self):
        points = series(date(2023, 1, 1), 500, 0.0005)
        self.assertEqual(metrics.max_drawdown(points), 0.0)

    def test_下落局面の最大下落率(self):
        points = [
            NavPoint(date(2025, 1, 1), 10_000.0),
            NavPoint(date(2025, 2, 1), 12_000.0),
            NavPoint(date(2025, 3, 1), 9_000.0),   # ピーク12000から-25%
            NavPoint(date(2025, 4, 1), 13_000.0),
        ]
        self.assertAlmostEqual(metrics.max_drawdown(points), -0.25, places=6)

    def test_ボラがほぼ0ならシャープは計算不能(self):
        points = series(date(2023, 1, 1), 500, 0.0003)
        self.assertIsNone(metrics.sharpe(points))

    def test_年率換算(self):
        points = [
            NavPoint(date(2024, 1, 1), 10_000.0),
            NavPoint(date(2026, 1, 1), 12_100.0),
        ]
        self.assertAlmostEqual(metrics.cagr(points), 0.1, places=3)


class ComputeTest(unittest.TestCase):
    def test_データが足りなければ例外(self):
        f = Fund(code="x", name="x", series=[NavPoint(date(2026, 1, 1), 10_000.0)])
        with self.assertRaises(metrics.InsufficientHistory):
            metrics.compute(f)

    def test_指標キーで引ける(self):
        m = metrics.compute(fund("a"))
        self.assertIsNotNone(m.get("return_12m"))
        self.assertEqual(m.get("expense_ratio"), 0.0)
        self.assertIsNone(m.get("return_99m"))


if __name__ == "__main__":
    unittest.main()
