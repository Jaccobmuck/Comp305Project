"""「どこに入れるか」と「なぜそこなのか」を日本語の文章にする.

スコアの内訳は数字のままでは判断材料になりにくい。入金を承認する前に
人が読んで納得できる形に直すのがこのモジュールの役目。

言い回しは「候補のなかで何位か」と「実際の値」の両方を出すようにした。
順位だけだと僅差なのか大差なのか分からず、値だけだと他と比べて高いのか
安いのか分からないため。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import MonthlyPlan, RankedFund

METRIC_LABELS: dict[str, str] = {
    "return_1m": "直近1か月の騰落率",
    "return_3m": "直近3か月の騰落率",
    "return_6m": "直近6か月の騰落率",
    "return_12m": "直近12か月の騰落率",
    "return_36m": "直近36か月の騰落率",
    "cagr": "全期間の年率リターン",
    "sharpe": "シャープレシオ",
    "volatility": "年率ボラティリティ",
    "max_drawdown": "最大下落率",
    "expense_ratio": "信託報酬",
}

PERCENT_METRICS = {
    "return_1m", "return_3m", "return_6m", "return_12m", "return_36m",
    "cagr", "volatility", "max_drawdown", "expense_ratio",
}

HIGH_VOLATILITY = 0.20
DEEP_DRAWDOWN = -0.30


@dataclass
class Rationale:
    """1本のファンドを選んだ理由."""

    code: str
    name: str
    amount: int
    reasons: list[str] = field(default_factory=list)
    cautions: list[str] = field(default_factory=list)


@dataclass
class Brief:
    """承認前に読む資料そのもの."""

    headline: str
    picks: list[Rationale] = field(default_factory=list)
    runner_up: str | None = None
    cautions: list[str] = field(default_factory=list)
    funding_line: str = ""


def _format(key: str, value: float | None) -> str:
    if value is None:
        return "-"
    if key in PERCENT_METRICS:
        digits = 3 if key == "expense_ratio" else 2
        return f"{value * 100:.{digits}f}%"
    return f"{value:.2f}"


def _rank_of(ranking: list[RankedFund], key: str, code: str) -> tuple[int, int]:
    """その指標で何位か。値が大きいほど良い向きに揃えて数える."""
    values = [(r.fund.code, r.metrics.get(key)) for r in ranking]
    values = [(c, v) for c, v in values if v is not None]
    if not values:
        return 0, 0
    # volatility と expense_ratio は小さいほど良いので昇順で並べる。
    ascending = key in ("volatility", "expense_ratio")
    values.sort(key=lambda cv: cv[1], reverse=not ascending)
    for i, (c, _) in enumerate(values, start=1):
        if c == code:
            return i, len(values)
    return 0, len(values)


def _standing(position: int, total: int) -> str:
    if position == 1:
        return "候補のなかで最も良い"
    if total and position <= max(2, total // 3):
        return f"候補{total}本中{position}位と上位"
    if total and position >= total:
        return f"候補{total}本中{position}位と最下位"
    return f"候補{total}本中{position}位"


def _reasons_for(ranked: RankedFund, ranking: list[RankedFund], limit: int = 4) -> list[str]:
    """スコアへの寄与が大きい順に、効いた指標を文章にする."""
    ordered = sorted(ranked.contributions.items(), key=lambda kv: -abs(kv[1]))
    out: list[str] = []
    for key, contribution in ordered[:limit]:
        label = METRIC_LABELS.get(key, key)
        value = _format(key, ranked.metrics.get(key))
        position, total = _rank_of(ranking, key, ranked.fund.code)
        standing = _standing(position, total) if position else ""
        direction = "押し上げ" if contribution >= 0 else "押し下げ"
        out.append(f"{label} {value}（{standing}）がスコアを {contribution:+.3f} {direction}ている")
    return out


def _cautions_for(ranked: RankedFund) -> list[str]:
    out: list[str] = []
    vol = ranked.metrics.volatility
    if vol is not None and vol >= HIGH_VOLATILITY:
        out.append(
            f"年率ボラティリティが {vol * 100:.1f}% ある。"
            "1年で2割前後動くことは珍しくないと見ておくこと"
        )
    dd = ranked.metrics.max_drawdown
    if dd is not None and dd <= DEEP_DRAWDOWN:
        out.append(
            f"データ期間中に最大 {dd * 100:.1f}% の下落局面があった。"
            "同じ規模の下げは再び起こりうる"
        )
    er = ranked.metrics.expense_ratio
    if er >= 0.01:
        out.append(f"信託報酬が年 {er * 100:.2f}% と高め。長期では効いてくる")
    return out


def build(plan: MonthlyPlan) -> Brief:
    """月次プランから、承認前に読む資料を組み立てる."""
    by_code = {r.fund.code: r for r in plan.ranking}

    if not plan.allocations:
        return Brief(
            headline="今月は積み立てられる候補がありません。",
            cautions=[e.reason for e in plan.excluded] or ["データ取得を確認すること。"],
        )

    if len(plan.allocations) == 1:
        only = plan.allocations[0]
        headline = f"今月は {only.fund.name} に {only.amount:,}円 を積み立てます。"
    else:
        headline = (
            f"今月は {len(plan.allocations)}本に合計 {plan.total_amount:,}円 を"
            "分けて積み立てます。"
        )

    picks: list[Rationale] = []
    for allocation in plan.allocations:
        ranked = by_code.get(allocation.fund.code)
        pick = Rationale(
            code=allocation.fund.code,
            name=allocation.fund.name,
            amount=allocation.amount,
        )
        if ranked:
            pick.reasons = _reasons_for(ranked, plan.ranking)
            pick.cautions = _cautions_for(ranked)
        else:
            # 現状維持で、持ち分がランキングから外れている場合。
            pick.reasons = ["前月からの継続。今月の評価対象には入っていない"]
        picks.append(pick)

    runner_up = None
    if len(plan.ranking) >= 2:
        top, second = plan.ranking[0], plan.ranking[1]
        gap = top.score - second.score
        runner_up = (
            f"2位は {second.fund.name}（スコア {second.score:+.3f}、"
            f"1位との差 {gap:.3f}）。"
        )
        if gap < 0.2:
            runner_up += "差が小さいので、来月に順位が入れ替わる可能性は十分ある。"

    cautions = list(plan.notes)
    if plan.changed_from_previous:
        cautions.append(
            "先月と積立先が変わる。積立設定を変えても、すでに買った分が"
            "売られるわけではない（今後の買付先が変わるだけ）"
        )
    for item in plan.excluded:
        cautions.append(f"{item.fund.name} は評価対象外: {item.reason}")

    return Brief(
        headline=headline,
        picks=picks,
        runner_up=runner_up,
        cautions=cautions,
        funding_line=f"楽天銀行から動かす金額は {plan.funding_amount:,}円。",
    )


def to_text(brief: Brief) -> str:
    """通知に載せる短い本文."""
    lines = [brief.headline]
    for pick in brief.picks:
        lines.append(f"\n■ {pick.name}  {pick.amount:,}円")
        for reason in pick.reasons:
            lines.append(f"  ・{reason}")
        for caution in pick.cautions:
            lines.append(f"  ! {caution}")
    if brief.runner_up:
        lines.append(f"\n{brief.runner_up}")
    if brief.funding_line:
        lines.append(brief.funding_line)
    if brief.cautions:
        lines.append("\n注意:")
        for caution in brief.cautions:
            lines.append(f"  ・{caution}")
    return "\n".join(lines)
