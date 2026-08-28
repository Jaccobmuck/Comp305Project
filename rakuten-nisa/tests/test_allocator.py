import unittest
from datetime import date

from helpers import series

from rakuten_nisa import nisa
from rakuten_nisa.allocator import AllocationPolicy, allocate, record
from rakuten_nisa.models import Fund, FundMetrics, RankedFund
from rakuten_nisa.state import State, SwitchRecord

TODAY = date(2026, 3, 1)


def ranked(code, score, quota="tsumitate"):
    fund = Fund(code=code, name=code, quota=quota, series=series(date(2023, 1, 1), 900, 0.0003))
    metrics = FundMetrics(code=code, name=code, as_of=TODAY, observations=900)
    return RankedFund(fund=fund, metrics=metrics, score=score)


class StrategyTest(unittest.TestCase):
    def test_top1は1位に全額(self):
        rows = [ranked("a", 1.0), ranked("b", 0.5)]
        policy = AllocationPolicy(strategy="top1", monthly_budget=50_000)
        allocations, _, _ = allocate(rows, policy, State(), TODAY)
        self.assertEqual([(a.fund.code, a.amount) for a in allocations], [("a", 50_000)])

    def test_equal_topnは上位3本に等分(self):
        rows = [ranked(c, s) for c, s in [("a", 1.0), ("b", 0.5), ("c", 0.1), ("d", -1.0)]]
        policy = AllocationPolicy(strategy="equal_topn", top_n=3, monthly_budget=30_000)
        allocations, _, _ = allocate(rows, policy, State(), TODAY)
        self.assertEqual([(a.fund.code, a.amount) for a in allocations],
                         [("a", 10_000), ("b", 10_000), ("c", 10_000)])

    def test_score_weightedは上位に厚く配る(self):
        rows = [ranked("a", 2.0), ranked("b", 1.0), ranked("c", 0.0)]
        policy = AllocationPolicy(strategy="score_weighted", top_n=3, monthly_budget=60_000)
        allocations, _, _ = allocate(rows, policy, State(), TODAY)
        amounts = {a.fund.code: a.amount for a in allocations}
        self.assertGreater(amounts["a"], amounts["b"])
        self.assertGreater(amounts["b"], amounts.get("c", 0))
        self.assertEqual(sum(amounts.values()), 60_000)

    def test_上限ウェイトを超えたぶんは他へ回る(self):
        rows = [ranked("a", 5.0), ranked("b", 0.1), ranked("c", 0.0)]
        policy = AllocationPolicy(
            strategy="score_weighted", top_n=3, monthly_budget=30_000, max_weight=0.4
        )
        allocations, _, _ = allocate(rows, policy, State(), TODAY)
        amounts = {a.fund.code: a.amount for a in allocations}
        self.assertLessEqual(amounts["a"], 12_000)
        self.assertEqual(sum(amounts.values()), 30_000)

    def test_未知の方針は例外(self):
        with self.assertRaises(ValueError):
            allocate([ranked("a", 1.0)], AllocationPolicy(strategy="nope"), State(), TODAY)


class RoundingTest(unittest.TestCase):
    def test_100円単位に丸めた端数は1位に寄せる(self):
        rows = [ranked("a", 1.0), ranked("b", 0.9), ranked("c", 0.8)]
        policy = AllocationPolicy(strategy="equal_topn", top_n=3, monthly_budget=10_000)
        allocations, _, _ = allocate(rows, policy, State(), TODAY)
        amounts = {a.fund.code: a.amount for a in allocations}
        # 10000/3 = 3333.33 -> 各3300、残り100を1位へ
        self.assertEqual(amounts, {"a": 3_400, "b": 3_300, "c": 3_300})
        self.assertEqual(sum(amounts.values()), 10_000)

    def test_最低額に満たない配分は落とす(self):
        rows = [ranked("a", 1.0), ranked("b", 0.5)]
        policy = AllocationPolicy(
            strategy="score_weighted", top_n=2, monthly_budget=200, max_weight=0.99
        )
        allocations, _, _ = allocate(rows, policy, State(), TODAY)
        for allocation in allocations:
            self.assertGreaterEqual(allocation.amount, nisa.MIN_ORDER_AMOUNT)


class QuotaTest(unittest.TestCase):
    def test_年間枠の残りまでしか積まない(self):
        state = State(year=2026, used_by_quota={"tsumitate": 1_150_000})
        policy = AllocationPolicy(strategy="top1", monthly_budget=100_000)
        allocations, notes, _ = allocate([ranked("a", 1.0)], policy, state, TODAY)
        self.assertEqual(allocations[0].amount, 50_000)
        self.assertTrue(any("年間残枠" in n for n in notes))

    def test_枠を使い切っていたら配分しない(self):
        state = State(year=2026, used_by_quota={"tsumitate": nisa.TSUMITATE_ANNUAL_LIMIT})
        policy = AllocationPolicy(strategy="top1", monthly_budget=100_000)
        allocations, _, _ = allocate([ranked("a", 1.0)], policy, state, TODAY)
        self.assertEqual(allocations, [])

    def test_つみたて枠と成長枠は別に数える(self):
        state = State(year=2026, used_by_quota={"tsumitate": nisa.TSUMITATE_ANNUAL_LIMIT})
        rows = [ranked("a", 1.0), ranked("g", 0.9, quota="growth")]
        policy = AllocationPolicy(strategy="equal_topn", top_n=2, monthly_budget=20_000)
        allocations, _, _ = allocate(rows, policy, state, TODAY)
        self.assertEqual([(a.fund.code, a.amount) for a in allocations], [("g", 10_000)])


class TurnoverTest(unittest.TestCase):
    def _rows(self):
        return [ranked("new", 1.0), ranked("held", 0.9)]

    def test_スコア差が小さいうちは乗り換えない(self):
        state = State(year=2026, current_allocation={"held": 100_000})
        policy = AllocationPolicy(
            strategy="top1", monthly_budget=100_000, min_score_improvement=0.5
        )
        allocations, notes, changed = allocate(self._rows(), policy, state, TODAY)
        self.assertEqual([a.fund.code for a in allocations], ["held"])
        self.assertFalse(changed)
        self.assertTrue(any("現状維持" in n for n in notes))

    def test_スコア差が十分なら乗り換える(self):
        state = State(year=2026, current_allocation={"held": 100_000})
        policy = AllocationPolicy(
            strategy="top1", monthly_budget=100_000, min_score_improvement=0.05
        )
        allocations, _, changed = allocate(self._rows(), policy, state, TODAY)
        self.assertEqual([a.fund.code for a in allocations], ["new"])
        self.assertTrue(changed)

    def test_年間の乗り換え上限に達したら動かさない(self):
        state = State(
            year=2026,
            current_allocation={"held": 100_000},
            switches=[
                SwitchRecord(on=f"2026-0{i}-01", from_code=None, to_code="x", reason="")
                for i in range(1, 4)
            ],
        )
        policy = AllocationPolicy(
            strategy="top1", monthly_budget=100_000, max_switches_per_year=3
        )
        allocations, notes, changed = allocate(self._rows(), policy, state, TODAY)
        self.assertEqual([a.fund.code for a in allocations], ["held"])
        self.assertTrue(any("乗り換え上限" in n for n in notes))

    def test_保有中のファンドが候補から消えたら乗り換え基準を無視して再配分する(self):
        # 償還や候補リストからの削除で持ち分が評価対象から消えた場合、
        # スコア差が基準に届かなくても動かないわけにはいかない。
        state = State(year=2026, current_allocation={"gone": 100_000})
        policy = AllocationPolicy(
            strategy="top1", monthly_budget=100_000, min_score_improvement=99.0
        )
        allocations, _, changed = allocate(self._rows(), policy, state, TODAY)
        self.assertEqual([a.fund.code for a in allocations], ["new"])
        self.assertTrue(changed)

    def test_乗り換え上限に達していても持ち分が消えていれば再配分する(self):
        state = State(
            year=2026,
            current_allocation={"gone": 100_000},
            switches=[
                SwitchRecord(on="2026-01-01", from_code=None, to_code="x", reason="")
            ],
        )
        policy = AllocationPolicy(
            strategy="top1", monthly_budget=100_000, max_switches_per_year=1
        )
        allocations, notes, _ = allocate(self._rows(), policy, state, TODAY)
        self.assertEqual([a.fund.code for a in allocations], ["new"])
        self.assertTrue(any("候補に残っていない" in n for n in notes))


class RecordTest(unittest.TestCase):
    def test_確定すると使用枠と積立先が更新される(self):
        state = State(year=2026)
        policy = AllocationPolicy(strategy="top1", monthly_budget=100_000)
        allocations, _, changed = allocate([ranked("a", 1.0)], policy, state, TODAY)
        record(state, allocations, TODAY, changed)
        self.assertEqual(state.used("tsumitate"), 100_000)
        self.assertEqual(state.current_allocation, {"a": 100_000})
        self.assertEqual(len(state.switches), 1)
        self.assertEqual(state.last_run, "2026-03-01")

    def test_変更が無い月は乗り換え履歴を増やさない(self):
        state = State(year=2026, current_allocation={"a": 100_000})
        policy = AllocationPolicy(strategy="top1", monthly_budget=100_000)
        allocations, _, changed = allocate([ranked("a", 1.0)], policy, state, TODAY)
        record(state, allocations, TODAY, changed)
        self.assertEqual(state.switches, [])


class EmptyTest(unittest.TestCase):
    def test_候補が無ければ注意書きだけ返す(self):
        allocations, notes, changed = allocate([], AllocationPolicy(), State(), TODAY)
        self.assertEqual(allocations, [])
        self.assertTrue(notes)
        self.assertFalse(changed)


if __name__ == "__main__":
    unittest.main()


class KeepCurrentShareTest(unittest.TestCase):
    def test_現状維持のときの比率は残っている持ち分の合計で割る(self):
        rows = [ranked("new", 1.0), ranked("held_a", 0.9), ranked("held_b", 0.85)]
        state = State(
            year=2026,
            # gone は候補から消えたファンド。比率の分母に混ぜてはいけない。
            current_allocation={"held_a": 30_000, "held_b": 10_000, "gone": 60_000},
        )
        policy = AllocationPolicy(
            strategy="top1", monthly_budget=100_000, min_score_improvement=0.5
        )
        allocations, _, _ = allocate(rows, policy, state, TODAY)
        shares = {a.fund.code: a.share for a in allocations}
        self.assertEqual(set(shares), {"held_a", "held_b"})
        self.assertAlmostEqual(shares["held_a"], 0.75)
        self.assertAlmostEqual(sum(shares.values()), 1.0)


class SwitchRecordTest(unittest.TestCase):
    def test_顔ぶれが同じで金額だけ動いた月は乗り換えに数えない(self):
        state = State(year=2026, current_allocation={"a": 60_000, "b": 40_000})
        rows = [ranked("a", 1.0), ranked("b", 0.9)]
        policy = AllocationPolicy(
            strategy="score_weighted", top_n=2, monthly_budget=100_000, max_weight=0.7
        )
        allocations, _, changed = allocate(rows, policy, state, TODAY)
        amounts = {a.fund.code: a.amount for a in allocations}
        self.assertNotEqual(amounts, {"a": 60_000, "b": 40_000})  # 金額は動いている
        record(state, allocations, TODAY, changed)
        self.assertEqual(state.switches, [])  # が、乗り換えではない

    def test_顔ぶれが変わった月だけ記録する(self):
        state = State(year=2026, current_allocation={"a": 100_000})
        rows = [ranked("b", 1.0), ranked("a", 0.9)]
        policy = AllocationPolicy(strategy="top1", monthly_budget=100_000)
        allocations, _, changed = allocate(rows, policy, state, TODAY)
        record(state, allocations, TODAY, changed)
        self.assertEqual(len(state.switches), 1)
        self.assertIn("追加: b", state.switches[0].reason)
        self.assertIn("除外: a", state.switches[0].reason)
