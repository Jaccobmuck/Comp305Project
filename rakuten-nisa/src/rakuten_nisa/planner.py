"""毎月の実行本体: データ取得 -> 評価 -> 配分 -> プラン."""

from __future__ import annotations

from datetime import date

from . import allocator, ranker, sources, state as state_mod
from .config import Config
from .models import Excluded, Fund, MonthlyPlan


def load_funds(
    config: Config, verbose: bool = True, as_of: date | None = None
) -> tuple[list[Fund], list[Excluded]]:
    """設定にある候補を1本ずつ読み込む。1本こけても全体は止めない.

    as_of を渡すと、その日より後の基準価額を落とす。過去日付で走らせて
    当時の判断を再現するとき、未来の値動きが混ざらないようにするため。
    """
    funds: list[Fund] = []
    failed: list[Excluded] = []
    for spec in config.funds:
        placeholder = Fund(code=spec.get("code", "?"), name=spec.get("name", spec.get("code", "?")))
        try:
            source = sources.get(spec["source"])
            fund = source.load(spec)
        except Exception as exc:
            failed.append(Excluded(placeholder, f"データ取得に失敗: {exc}"))
            if verbose:
                print(f"  × {placeholder.code}: {exc}")
            continue

        if as_of is not None:
            fund.series = [p for p in fund.sorted_series() if p.on <= as_of]
            if not fund.series:
                failed.append(Excluded(fund, f"{as_of} 以前の基準価額が無い"))
                if verbose:
                    print(f"  × {fund.code}: {as_of} 以前のデータが無い")
                continue

        funds.append(fund)
        if verbose:
            latest = fund.sorted_series()[-1]
            print(f"  ✓ {fund.code} {fund.name}: {len(fund.series)}件 (最新 {latest.on})")
    return funds, failed


def funding_amount(config: Config, total: int) -> int:
    """楽天銀行から楽天証券へ動かす必要がある金額."""
    if config.funding_method == "rakuten_card":
        # カード決済は証券口座の残高を使わないので入金は不要。
        return 0
    return max(0, total - config.securities_balance)


def build_plan(config: Config, today: date | None = None, verbose: bool = True) -> MonthlyPlan:
    today = today or date.today()

    if verbose:
        print("候補ファンドの基準価額を取得中...")
    funds, failed = load_funds(config, verbose, as_of=today)

    ranked, excluded = ranker.rank(
        funds,
        weights=config.weights,
        min_history_months=config.min_history_months,
        risk_free_rate=config.risk_free_rate,
        windows=config.windows,
    )

    current = state_mod.load(config.state_file)
    current.roll_over(today)

    allocations, notes, changed = allocator.allocate(ranked, config.policy, current, today)
    total = sum(a.amount for a in allocations)

    return MonthlyPlan(
        as_of=today,
        allocations=allocations,
        total_amount=total,
        funding_amount=funding_amount(config, total),
        ranking=ranked,
        excluded=failed + excluded,
        notes=notes,
        changed_from_previous=changed,
    )


def commit_plan(config: Config, plan: MonthlyPlan) -> None:
    """プランを実行済みとして状態に記録する(apply / 承認ボタンから呼ぶ)."""
    current = state_mod.load(config.state_file)
    current.roll_over(plan.as_of)
    allocator.record(current, plan.allocations, plan.as_of, plan.changed_from_previous)

    month = plan.as_of.strftime("%Y-%m")
    entry = state_mod.HistoryEntry(
        on=plan.as_of.isoformat(),
        month=month,
        total=plan.total_amount,
        funding=plan.funding_amount,
        changed=plan.changed_from_previous,
        allocations={a.fund.code: a.amount for a in plan.allocations},
        scores={a.fund.code: round(a.score, 4) for a in plan.allocations},
        names={a.fund.code: a.fund.name for a in plan.allocations},
        quota_used=dict(current.used_by_quota),
    )
    # 同じ月を --force で確定し直したときは、履歴も上書きして1件に保つ。
    existing = current.find_month(month)
    if existing is not None:
        current.history[current.history.index(existing)] = entry
    else:
        current.history.append(entry)
    current.history.sort(key=lambda h: h.month)

    state_mod.save(config.state_file, current)
