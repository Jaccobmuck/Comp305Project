"""設定ファイルからレポート生成まで、サンプルデータで一通り動かす."""

import os
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import helpers

from rakuten_nisa import cli, config as config_mod, planner, report
from rakuten_nisa.state import load as load_state

SAMPLE_CONFIG = helpers.ROOT / "config.sample.yaml"
TODAY = date(2026, 8, 28)


class ConfigTest(unittest.TestCase):
    def test_サンプル設定が読める(self):
        config = config_mod.load(SAMPLE_CONFIG)
        self.assertEqual(config.monthly_amount, 100_000)
        self.assertEqual(config.funding_method, "money_bridge")
        self.assertEqual(len(config.funds), 5)

    def test_同梱の設定例も読める(self):
        config = config_mod.load(helpers.ROOT / "config.example.yaml")
        self.assertTrue(config.funds)

    def test_環境変数が展開される(self):
        os.environ["NISA_TEST_HOOK"] = "https://example.test/hook"
        try:
            with TemporaryDirectory() as tmp:
                path = Path(tmp) / "c.yaml"
                path.write_text(
                    "notify:\n  webhook_url: ${NISA_TEST_HOOK}\n"
                    "funds:\n  - code: a\n    source: csv\n    path: x.csv\n",
                    encoding="utf-8",
                )
                config = config_mod.load(path)
            self.assertEqual(config.webhook_url, "https://example.test/hook")
        finally:
            del os.environ["NISA_TEST_HOOK"]

    def _bad(self, body: str):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.yaml"
            path.write_text(body, encoding="utf-8")
            with self.assertRaises(config_mod.ConfigError):
                config_mod.load(path)

    def test_候補が空なら弾く(self):
        self._bad("funds: []\n")

    def test_入金方法が不正なら弾く(self):
        self._bad("funding:\n  method: 現金書留\nfunds:\n  - code: a\n    source: csv\n")

    def test_codeの重複を弾く(self):
        self._bad(
            "funds:\n  - code: a\n    source: csv\n    path: x\n"
            "  - code: a\n    source: csv\n    path: y\n"
        )

    def test_必須項目の欠落を弾く(self):
        self._bad("funds:\n  - name: sourceが無い\n")

    def test_設定ファイルが無ければ弾く(self):
        with self.assertRaises(config_mod.ConfigError):
            config_mod.load("/nonexistent/config.yaml")


class PlanTest(unittest.TestCase):
    def _config(self, tmp: str):
        config = config_mod.load(SAMPLE_CONFIG)
        config.state_file = Path(tmp) / "state.json"
        config.report_dir = Path(tmp) / "reports"
        return config

    def test_サンプルデータでプランが立つ(self):
        with TemporaryDirectory() as tmp:
            plan = planner.build_plan(self._config(tmp), today=TODAY, verbose=False)
        self.assertEqual(plan.total_amount, 100_000)
        self.assertEqual(plan.funding_amount, 100_000)
        self.assertEqual(len(plan.allocations), 1)
        # 履歴の短いファンドは対象外になっている
        self.assertIn("newfund-2025", [e.fund.code for e in plan.excluded])

    def test_マネーブリッジ以外の入金額(self):
        with TemporaryDirectory() as tmp:
            config = self._config(tmp)
            config.funding_method = "rakuten_card"
            plan = planner.build_plan(config, today=TODAY, verbose=False)
            self.assertEqual(plan.funding_amount, 0)

            config.funding_method = "manual"
            config.securities_balance = 30_000
            plan = planner.build_plan(config, today=TODAY, verbose=False)
            self.assertEqual(plan.funding_amount, 70_000)

    def test_取得に失敗したファンドは対象外として残る(self):
        with TemporaryDirectory() as tmp:
            config = self._config(tmp)
            config.funds = list(config.funds) + [
                {"code": "broken", "name": "壊れた指定", "source": "csv", "path": "/no/such.csv"}
            ]
            plan = planner.build_plan(config, today=TODAY, verbose=False)
        reasons = {e.fund.code: e.reason for e in plan.excluded}
        self.assertIn("broken", reasons)
        self.assertIn("データ取得に失敗", reasons["broken"])
        # 1本こけても残りで配分できている
        self.assertEqual(plan.total_amount, 100_000)

    def test_確定するとstateに書かれる(self):
        with TemporaryDirectory() as tmp:
            config = self._config(tmp)
            plan = planner.build_plan(config, today=TODAY, verbose=False)
            planner.commit_plan(config, plan)
            saved = load_state(config.state_file)
        self.assertEqual(saved.year, 2026)
        self.assertEqual(saved.used("tsumitate"), 100_000)
        self.assertEqual(saved.last_run, "2026-08-28")


class ReportTest(unittest.TestCase):
    def _plan(self, tmp, **overrides):
        config = config_mod.load(SAMPLE_CONFIG)
        config.state_file = Path(tmp) / "state.json"
        config.report_dir = Path(tmp) / "reports"
        for key, value in overrides.items():
            setattr(config, key, value)
        return config, planner.build_plan(config, today=TODAY, verbose=False)

    def test_マークダウンに必要な節がそろう(self):
        with TemporaryDirectory() as tmp:
            config, plan = self._plan(tmp)
            markdown = report.to_markdown(config, plan)
        for heading in ("# つみたてプラン", "## 今月の積立設定", "## 入金", "## ランキング"):
            self.assertIn(heading, markdown)
        self.assertIn("投資助言ではない", markdown)
        self.assertIn("100,000円", markdown)

    def test_入金方法ごとに手順が変わる(self):
        with TemporaryDirectory() as tmp:
            config, plan = self._plan(tmp, funding_method="rakuten_card")
            self.assertIn("入金作業は不要", report.to_markdown(config, plan))
        with TemporaryDirectory() as tmp:
            config, plan = self._plan(tmp, funding_method="money_bridge")
            self.assertIn("スイープ", report.to_markdown(config, plan))

    def test_端末向けの要約も出る(self):
        with TemporaryDirectory() as tmp:
            config, plan = self._plan(tmp)
            text = report.to_console(config, plan)
        self.assertIn("つみたてプラン", text)
        self.assertIn("合計", text)


class CliTest(unittest.TestCase):
    def _argv(self, tmp, *rest):
        config = config_mod.load(SAMPLE_CONFIG)
        path = Path(tmp) / "c.yaml"
        # サンプル設定を、状態とレポートだけ一時ディレクトリに向けて写す
        text = SAMPLE_CONFIG.read_text(encoding="utf-8")
        text = text.replace("state_file: .sample-state.json", f"state_file: {tmp}/state.json")
        text = text.replace("output_dir: reports", f"output_dir: {tmp}/reports")
        text = text.replace("path: data/sample/", f"path: {helpers.ROOT}/data/sample/")
        path.write_text(text, encoding="utf-8")
        self.assertTrue(config.funds)
        return ["--config", str(path), "--on", "2026-08-28", "--quiet", *rest]

    def test_plan_は_state_を書かない(self):
        with TemporaryDirectory() as tmp:
            self.assertEqual(cli.main(self._argv(tmp, "plan")), 0)
            self.assertFalse((Path(tmp) / "state.json").exists())
            self.assertTrue((Path(tmp) / "reports" / "2026-08.md").exists())

    def test_apply_は_state_を書く(self):
        with TemporaryDirectory() as tmp:
            self.assertEqual(cli.main(self._argv(tmp, "apply")), 0)
            self.assertTrue((Path(tmp) / "state.json").exists())

    def test_同じ月に二度applyしない(self):
        with TemporaryDirectory() as tmp:
            self.assertEqual(cli.main(self._argv(tmp, "apply")), 0)
            self.assertEqual(cli.main(self._argv(tmp, "apply")), 3)
            self.assertEqual(cli.main(self._argv(tmp, "apply", "--force")), 0)
            saved = load_state(Path(tmp) / "state.json")
        # --force で二重計上されることは承知のうえ(明示的に指定したときだけ)
        self.assertEqual(saved.used("tsumitate"), 200_000)

    def test_rank_と_state_が動く(self):
        with TemporaryDirectory() as tmp:
            self.assertEqual(cli.main(self._argv(tmp, "rank")), 0)
            self.assertEqual(cli.main(self._argv(tmp, "state")), 0)

    def test_設定エラーは終了コード2(self):
        self.assertEqual(cli.main(["--config", "/nope.yaml", "plan"]), 2)


if __name__ == "__main__":
    unittest.main()
