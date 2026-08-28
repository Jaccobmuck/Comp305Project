"""ランキングから「今月いくらをどのファンドに積むか」を決める.

方針は3つ。

- ``top1``          : 1位に全額。「一番伸びているものに全部」という素直な形。
- ``equal_topn``    : 上位N本に等分。1位の順位変動に振り回されにくい。
- ``score_weighted``: 上位N本にスコア加重。1位に厚く、しかし集中しすぎない。

いずれの方針でも最後に、100円単位への丸め・NISA年間枠・乗り換え抑制
(スコア差が小さいうちは動かさない)を通す。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from . import nisa
from .models import Allocation, RankedFund
from .state import State, SwitchRecord


@dataclass
class AllocationPolicy:
    strategy: str = "top1"
    top_n: int = 1
    monthly_budget: int = 100_000
    min_score_improvement: float = 0.0
    """現在の積立先を降ろすのに必要なスコア差。0 なら毎月そのまま1位に従う。"""

    max_switches_per_year: int | None = None
    max_weight: float = 1.0
    """1本あたりの上限ウェイト。0.5 なら1本に半分以上は入れない。"""


def _raw_weights(policy: AllocationPolicy, ranked: list[RankedFund]) -> dict[str, float]:
    """丸めや枠の制約を入れる前の、方針そのままのウェイト."""
    if not ranked:
        return {}

    if policy.strategy == "top1":
        return {ranked[0].fund.code: 1.0}

    top = ranked[: max(1, policy.top_n)]

    if policy.strategy == "equal_topn":
        return {r.fund.code: 1.0 / len(top) for r in top}

    if policy.strategy == "score_weighted":
        # スコアは負にもなるので、最下位を0とする平行移動をしてから正規化する。
        floor = min(r.score for r in top)
        shifted = {r.fund.code: r.score - floor + 1e-6 for r in top}
        total = sum(shifted.values())
        return {code: value / total for code, value in shifted.items()}

    raise ValueError(f"未知の配分方針: {policy.strategy}")


def _apply_max_weight(weights: dict[str, float], cap: float) -> dict[str, float]:
    """上限ウェイトを超えた分を他へ配り直す(収束するまで繰り返す)."""
    if cap >= 1.0 or not weights:
        return weights
    weights = dict(weights)
    for _ in range(len(weights)):
        over = {c: w for c, w in weights.items() if w > cap + 1e-12}
        if not over:
            break
        spill = sum(w - cap for w in over.values())
        under = [c for c in weights if c not in over]
        if not under:
            break
        for c in over:
            weights[c] = cap
        share = spill / len(under)
        for c in under:
            weights[c] += share
    return weights


def _should_keep_current(
    policy: AllocationPolicy,
    ranked: list[RankedFund],
    state: State,
    today: date,
) -> tuple[bool, str]:
    """乗り換えを見送るべきかを判定する.

    毎月の順位入れ替えにそのまま追随すると、値動きのブレを高値掴みで
    拾い続けることになりやすい。スコア差と年間乗り換え回数で歯止めをかける。
    """
    current = set(state.current_allocation)
    if not current or not ranked:
        return False, ""

    leader = ranked[0]
    if leader.fund.code in current:
        return False, ""

    if policy.max_switches_per_year is not None:
        done = state.switches_in_year(today.year)
        if done >= policy.max_switches_per_year:
            return True, (
                f"今年の乗り換え上限 {policy.max_switches_per_year} 回に到達しているため"
                f"現状維持(実績 {done} 回)"
            )

    held_scores = [r.score for r in ranked if r.fund.code in current]
    if held_scores and policy.min_score_improvement > 0:
        gap = leader.score - max(held_scores)
        if gap < policy.min_score_improvement:
            return True, (
                f"1位 {leader.fund.name} と現在の積立先のスコア差が {gap:.3f} で、"
                f"乗り換え基準 {policy.min_score_improvement:.3f} に届かないため現状維持"
            )
    return False, ""


def allocate(
    ranked: list[RankedFund],
    policy: AllocationPolicy,
    state: State,
    today: date,
) -> tuple[list[Allocation], list[str], bool]:
    """配分・注意書き・前月から変更があったかを返す."""
    notes: list[str] = []
    if not ranked:
        return [], ["評価できたファンドが1本も無かった。データ取得を確認すること。"], False

    keep, reason = _should_keep_current(policy, ranked, state, today)
    if keep:
        notes.append(reason)
        by_code = {r.fund.code: r for r in ranked}
        retained = {
            code: amount
            for code, amount in state.current_allocation.items()
            if code in by_code
        }
        # 比率は「今も候補に残っている持ち分」に対する割合として出す。
        retained_total = sum(retained.values())
        held = [
            Allocation(
                fund=by_code[code].fund,
                amount=amount,
                score=by_code[code].score,
                share=amount / retained_total if retained_total else 0.0,
            )
            for code, amount in retained.items()
        ]
        if held:
            return held, notes, False
        notes.append("現在の積立先が候補に残っていないため、現状維持を取り消して再配分する。")

    weights = _apply_max_weight(_raw_weights(policy, ranked), policy.max_weight)
    by_code = {r.fund.code: r for r in ranked}

    # 100円単位に切り捨てるため端数が出る。端数は上位から順に、
    # 上限ウェイトを破らない範囲で100円ずつ配る。
    amounts: dict[str, int] = {}
    for code, weight in weights.items():
        amounts[code] = nisa.round_to_unit(int(policy.monthly_budget * weight))

    cap = int(policy.max_weight * policy.monthly_budget)
    leftover = nisa.round_to_unit(policy.monthly_budget - sum(amounts.values()))
    order = [r.fund.code for r in ranked if r.fund.code in amounts]
    while leftover >= nisa.ORDER_UNIT:
        placed = False
        for code in order:
            if leftover < nisa.ORDER_UNIT:
                break
            if amounts[code] + nisa.ORDER_UNIT <= cap:
                amounts[code] += nisa.ORDER_UNIT
                leftover -= nisa.ORDER_UNIT
                placed = True
        if not placed:
            # 全員が上限に張り付いている。残りは積まない(予算より少なくなる)。
            notes.append(
                f"上限比率 {policy.max_weight:.0%} の制約で {leftover:,}円 を配分できなかった。"
                "予算を下げるか max_weight を上げること。"
            )
            break

    # NISAの年間枠。同じ枠に複数本入るので、上位から順に消化していく。
    used = dict(state.used_by_quota)
    allocations: list[Allocation] = []
    for ranked_fund in ranked:
        code = ranked_fund.fund.code
        requested = amounts.get(code, 0)
        if requested < nisa.MIN_ORDER_AMOUNT:
            continue
        quota = ranked_fund.fund.quota
        check = nisa.clamp_to_quota(quota, requested, used.get(quota, 0))
        if check.capped:
            notes.append(check.message)
        if check.allowed <= 0:
            continue
        used[quota] = used.get(quota, 0) + check.allowed
        allocations.append(
            Allocation(
                fund=ranked_fund.fund,
                amount=check.allowed,
                score=ranked_fund.score,
                share=0.0,
            )
        )

    total = sum(a.amount for a in allocations)
    for allocation in allocations:
        allocation.share = allocation.amount / total if total else 0.0

    changed = {a.fund.code: a.amount for a in allocations} != state.current_allocation
    return allocations, notes, changed


def record(state: State, allocations: list[Allocation], today: date, changed: bool) -> None:
    """確定した配分を状態に書き戻す.

    乗り換え履歴に載せるのは「積立先の顔ぶれが変わった月」だけ。
    score_weighted のように毎月わずかに金額が動く方針だと、金額差まで
    乗り換えと数えてしまい、max_switches_per_year が空振りするため。
    """
    new_allocation = {a.fund.code: a.amount for a in allocations}
    previous_codes = set(state.current_allocation)
    new_codes = set(new_allocation)

    if new_codes and new_codes != previous_codes:
        added = sorted(new_codes - previous_codes)
        dropped = sorted(previous_codes - new_codes)
        state.switches.append(
            SwitchRecord(
                on=today.isoformat(),
                from_code=", ".join(sorted(previous_codes)) or None,
                to_code=", ".join(sorted(new_codes)),
                reason="；".join(
                    part
                    for part in (
                        f"追加: {', '.join(added)}" if added else "",
                        f"除外: {', '.join(dropped)}" if dropped else "",
                    )
                    if part
                ),
            )
        )
    for allocation in allocations:
        quota = allocation.fund.quota
        state.used_by_quota[quota] = state.used(quota) + allocation.amount
    state.current_allocation = new_allocation
    state.last_run = today.isoformat()
