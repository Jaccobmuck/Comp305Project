"""「なぜそこなのか」の文章生成."""

import unittest
from datetime import date

import helpers  # noqa: F401

from rakuten_nisa import config as config_mod, planner, rationale

SAMPLE_CONFIG = helpers.ROOT / "config.sample.yaml"
TODAY = date(2026, 8, 28)


class BriefTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = config_mod.load(SAMPLE_CONFIG)
        cls.plan = planner.build_plan(cls.config, today=TODAY, verbose=False)
        cls.brief = rationale.build(cls.plan)

    def test_見出しに金額とファンド名が入る(self):
        self.assertIn("100,000円", self.brief.headline)
        self.assertIn("eMAXIS Slim 米国株式(S&P500)", self.brief.headline)

    def test_選んだ本数ぶんの理由が出る(self):
        self.assertEqual(len(self.brief.picks), len(self.plan.allocations))
        for pick in self.brief.picks:
            self.assertTrue(pick.reasons, f"{pick.code} の理由が空")

    def test_理由には指標名と実際の値と順位が入る(self):
        text = " ".join(self.brief.picks[0].reasons)
        self.assertIn("騰落率", text)
        self.assertIn("%", text)
        self.assertIn("候補", text)

    def test_2位との差に触れる(self):
        self.assertIsNotNone(self.brief.runner_up)
        self.assertIn("2位は", self.brief.runner_up)

    def test_入金額の一文が出る(self):
        self.assertIn("100,000円", self.brief.funding_line)

    def test_通知本文にまとまる(self):
        text = rationale.to_text(self.brief)
        self.assertIn(self.brief.headline, text)
        self.assertIn("楽天銀行から動かす金額", text)


class EdgeTest(unittest.TestCase):
    def test_配分が空でも文章になる(self):
        config = config_mod.load(SAMPLE_CONFIG)
        # 全候補の履歴要件を満たせない年数にして、評価対象を空にする
        config.min_history_months = 600
        plan = planner.build_plan(config, today=TODAY, verbose=False)
        brief = rationale.build(plan)
        self.assertIn("積み立てられる候補がありません", brief.headline)
        self.assertTrue(brief.cautions)

    def test_複数本のときは合計を見出しにする(self):
        config = config_mod.load(SAMPLE_CONFIG)
        config.policy.strategy = "equal_topn"
        config.policy.top_n = 3
        plan = planner.build_plan(config, today=TODAY, verbose=False)
        brief = rationale.build(plan)
        self.assertIn("3本に合計", brief.headline)
        self.assertEqual(len(brief.picks), 3)

    def test_荒い値動きには注意書きが付く(self):
        config = config_mod.load(SAMPLE_CONFIG)
        config.policy.strategy = "equal_topn"
        config.policy.top_n = 4
        plan = planner.build_plan(config, today=TODAY, verbose=False)
        brief = rationale.build(plan)
        cautions = " ".join(c for p in brief.picks for c in p.cautions)
        # サンプルには年率26%のファンドが入っている
        self.assertIn("ボラティリティ", cautions)


if __name__ == "__main__":
    unittest.main()
