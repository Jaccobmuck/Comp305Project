import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import helpers  # noqa: F401

from rakuten_nisa import nisa, state as state_mod


class QuotaTest(unittest.TestCase):
    def test_残枠が足りていればそのまま(self):
        check = nisa.clamp_to_quota("tsumitate", 100_000, 0)
        self.assertEqual(check.allowed, 100_000)
        self.assertFalse(check.capped)

    def test_残枠まで切り詰める(self):
        check = nisa.clamp_to_quota("tsumitate", 100_000, 1_150_000)
        self.assertEqual(check.allowed, 50_000)
        self.assertTrue(check.capped)
        self.assertIn("減額", check.message)

    def test_残枠が最低額未満なら0(self):
        check = nisa.clamp_to_quota("tsumitate", 100_000, nisa.TSUMITATE_ANNUAL_LIMIT - 50)
        self.assertEqual(check.allowed, 0)

    def test_成長投資枠は上限が別(self):
        self.assertEqual(nisa.annual_limit("growth"), 2_400_000)
        self.assertEqual(
            nisa.annual_limit("tsumitate") + nisa.annual_limit("growth"),
            nisa.TOTAL_ANNUAL_LIMIT,
        )

    def test_未知の枠は例外(self):
        with self.assertRaises(ValueError):
            nisa.annual_limit("ideco")

    def test_100円単位に切り捨てる(self):
        self.assertEqual(nisa.round_to_unit(3_333), 3_300)
        self.assertEqual(nisa.round_to_unit(99), 0)
        self.assertEqual(nisa.round_to_unit(-5), 0)


class StateTest(unittest.TestCase):
    def test_保存して読み直せる(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "state.json"
            original = state_mod.State(
                year=2026,
                used_by_quota={"tsumitate": 300_000},
                current_allocation={"a": 100_000},
                last_run="2026-03-01",
            )
            original.switches.append(
                state_mod.SwitchRecord(on="2026-01-01", from_code=None, to_code="a", reason="初回")
            )
            state_mod.save(path, original)
            loaded = state_mod.load(path)

        self.assertEqual(loaded.year, 2026)
        self.assertEqual(loaded.used("tsumitate"), 300_000)
        self.assertEqual(loaded.current_allocation, {"a": 100_000})
        self.assertEqual(loaded.switches[0].to_code, "a")

    def test_無いファイルは空の状態(self):
        with TemporaryDirectory() as tmp:
            loaded = state_mod.load(Path(tmp) / "none.json")
        self.assertEqual(loaded.year, 0)
        self.assertEqual(loaded.current_allocation, {})

    def test_年をまたぐと使用枠がリセットされる(self):
        current = state_mod.State(year=2025, used_by_quota={"tsumitate": 1_200_000})
        current.roll_over(date(2026, 1, 5))
        self.assertEqual(current.year, 2026)
        self.assertEqual(current.used("tsumitate"), 0)

    def test_同じ年ならリセットしない(self):
        current = state_mod.State(year=2026, used_by_quota={"tsumitate": 500_000})
        current.roll_over(date(2026, 7, 1))
        self.assertEqual(current.used("tsumitate"), 500_000)

    def test_年内の乗り換え回数を数える(self):
        current = state_mod.State(
            switches=[
                state_mod.SwitchRecord(on="2025-11-01", from_code=None, to_code="a", reason=""),
                state_mod.SwitchRecord(on="2026-01-01", from_code="a", to_code="b", reason=""),
                state_mod.SwitchRecord(on="2026-05-01", from_code="b", to_code="c", reason=""),
            ]
        )
        self.assertEqual(current.switches_in_year(2026), 2)

    def test_保存されるJSONは人が読める(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            state_mod.save(path, state_mod.State(year=2026, current_allocation={"日本株": 1000}))
            raw = path.read_text(encoding="utf-8")
        self.assertIn("日本株", raw)  # ensure_ascii=False で書けている
        self.assertEqual(json.loads(raw)["year"], 2026)


if __name__ == "__main__":
    unittest.main()
