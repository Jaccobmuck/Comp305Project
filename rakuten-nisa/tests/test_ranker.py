import unittest
from datetime import date

from helpers import series

from rakuten_nisa import ranker
from rakuten_nisa.models import Fund


def make(code, growth, wobble=0.01, days=900, er=0.0):
    return Fund(
        code=code,
        name=code,
        expense_ratio=er,
        series=series(date(2023, 1, 1), days, growth, wobble),
    )


class RankTest(unittest.TestCase):
    def test_伸びが大きいほうが上位(self):
        ranked, _ = ranker.rank([make("slow", 0.0001), make("fast", 0.0006)])
        self.assertEqual([r.fund.code for r in ranked], ["fast", "slow"])

    def test_履歴が短いものは除外される(self):
        ranked, excluded = ranker.rank(
            [make("long", 0.0003), make("short", 0.0009, days=100)]
        )
        self.assertEqual([r.fund.code for r in ranked], ["long"])
        self.assertEqual(len(excluded), 1)
        self.assertIn("運用期間が短い", excluded[0].reason)

    def test_信託報酬の重みだけなら安いほうが上位(self):
        ranked, _ = ranker.rank(
            [make("cheap", 0.0003, er=0.0001), make("pricey", 0.0003, er=0.02)],
            weights={"expense_ratio": -1.0},
        )
        self.assertEqual(ranked[0].fund.code, "cheap")

    def test_リターンが同じならボラが低いほうが上位(self):
        ranked, _ = ranker.rank(
            [make("calm", 0.0003, wobble=0.002), make("wild", 0.0003, wobble=0.05)],
            weights={"volatility": -1.0},
        )
        self.assertEqual(ranked[0].fund.code, "calm")

    def test_スコアの内訳が重みの数だけ出る(self):
        weights = {"return_12m": 1.0, "volatility": -0.5}
        ranked, _ = ranker.rank([make("a", 0.0003), make("b", 0.0005)], weights=weights)
        self.assertEqual(set(ranked[0].contributions), set(weights))
        self.assertAlmostEqual(sum(ranked[0].contributions.values()), ranked[0].score)

    def test_候補が空なら空のランキング(self):
        ranked, excluded = ranker.rank([])
        self.assertEqual(ranked, [])
        self.assertEqual(excluded, [])

    def test_必要な指標が取れないものは比較対象から外す(self):
        # 36か月の実績が無いファンドを return_36m で評価しようとした場合
        ranked, excluded = ranker.rank(
            [make("a", 0.0003, days=500), make("b", 0.0005, days=1400)],
            weights={"return_36m": 1.0},
        )
        self.assertEqual([r.fund.code for r in ranked], ["b"])
        self.assertIn("指標を計算できない", excluded[0].reason)


if __name__ == "__main__":
    unittest.main()
