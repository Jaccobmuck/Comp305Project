"""月次プランを人が読める形にする(Markdown / コンソール)."""

from __future__ import annotations

from . import rationale as rationale_mod
from .config import FUNDING_METHODS, Config
from .models import MonthlyPlan


def _pct(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "-"
    return f"{value * 100:.{digits}f}%"


def funding_steps(config: Config, plan: MonthlyPlan) -> list[str]:
    """入金方法ごとの、人がやる作業."""
    method = config.funding_method
    if method == "rakuten_card":
        return [
            "楽天カードクレジット決済のため、楽天銀行から楽天証券への入金作業は不要。",
            f"楽天証券の積立設定で、下表の金額(合計 {plan.total_amount:,}円)になっているか確認する。",
            "カード決済の積立は毎月上限10万円。引落は楽天カードの通常の引落日にまとめて行われる。",
        ]
    if method == "rakuten_cash":
        return [
            f"楽天キャッシュへの自動チャージ額が月 {plan.funding_amount:,}円 以上になっているか確認する。",
            "チャージ元は楽天カード。楽天キャッシュ決済の積立は毎月上限5万円。",
            "自動チャージ設定: 楽天ペイアプリ > 楽天キャッシュ > チャージ > 定期(オートチャージ)。",
        ]
    if method == "money_bridge":
        return [
            f"買付日に証券口座で {plan.funding_amount:,}円 が不足していれば、"
            "マネーブリッジの自動入出金(スイープ)で楽天銀行から自動的に入金される。",
            "楽天銀行側の残高がこの金額を下回っていないことだけ確認する。",
            "設定確認: 楽天証券 > マイメニュー > マネーブリッジ > 自動入出金(スイープ)が「利用する」。",
        ]
    return [
        f"楽天銀行から楽天証券へ {plan.funding_amount:,}円 を入金する"
        "(楽天銀行アプリ > 振込・入金、またはリアルタイム入金)。",
        "買付日の前営業日までに反映させること。",
    ]


def to_markdown(config: Config, plan: MonthlyPlan) -> str:
    lines: list[str] = []
    lines.append(f"# つみたてプラン {plan.as_of:%Y-%m-%d}")
    lines.append("")

    if plan.changed_from_previous:
        lines.append("**前回から積立先が変わっている。** 楽天証券の積立設定の変更が必要。")
    else:
        lines.append("前回から積立先の変更なし。設定はそのままでよい。")
    lines.append("")

    lines.append("## 今月の積立設定")
    lines.append("")
    if plan.allocations:
        lines.append("| ファンド | NISA枠 | 月額 | 比率 | スコア |")
        lines.append("| --- | --- | ---: | ---: | ---: |")
        for a in plan.allocations:
            quota = "つみたて投資枠" if a.fund.quota == "tsumitate" else "成長投資枠"
            lines.append(
                f"| {a.fund.name} | {quota} | {a.amount:,}円 | {a.share * 100:.1f}% | {a.score:+.3f} |"
            )
        lines.append(f"| **合計** | | **{plan.total_amount:,}円** | | |")
    else:
        lines.append("配分できるファンドが無かった。下の除外理由を確認すること。")
    lines.append("")

    brief = rationale_mod.build(plan)
    lines.append("## なぜこの配分なのか")
    lines.append("")
    lines.append(brief.headline)
    lines.append("")
    for pick in brief.picks:
        lines.append(f"### {pick.name} — {pick.amount:,}円")
        lines.append("")
        for reason in pick.reasons:
            lines.append(f"- {reason}")
        for caution in pick.cautions:
            lines.append(f"- ⚠️ {caution}")
        lines.append("")
    if brief.runner_up:
        lines.append(brief.runner_up)
        lines.append("")

    lines.append("## 入金")
    lines.append("")
    lines.append(f"方法: **{FUNDING_METHODS[config.funding_method]}**")
    lines.append("")
    lines.append(f"楽天銀行から動かす金額: **{plan.funding_amount:,}円**")
    if config.securities_balance and config.funding_method != "rakuten_card":
        lines.append("")
        lines.append(
            f"(買付予定 {plan.total_amount:,}円 - 証券口座の残高 "
            f"{config.securities_balance:,}円)"
        )
    lines.append("")
    for step in funding_steps(config, plan):
        lines.append(f"- {step}")
    lines.append("")

    if brief.cautions:
        lines.append("## 注意")
        lines.append("")
        for caution in brief.cautions:
            lines.append(f"- {caution}")
        lines.append("")

    lines.append("## ランキング")
    lines.append("")
    if plan.ranking:
        lines.append(
            "| # | ファンド | スコア | 1か月 | 3か月 | 6か月 | 12か月 | 年率 | ボラ | 最大下落 | シャープ | 信託報酬 |"
        )
        lines.append("| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for i, r in enumerate(plan.ranking, start=1):
            m = r.metrics
            sharpe = "-" if m.sharpe is None else f"{m.sharpe:.2f}"
            lines.append(
                f"| {i} | {m.name} | {r.score:+.3f} | {_pct(m.returns.get(1))} | "
                f"{_pct(m.returns.get(3))} | {_pct(m.returns.get(6))} | {_pct(m.returns.get(12))} | "
                f"{_pct(m.cagr)} | {_pct(m.volatility)} | {_pct(m.max_drawdown)} | {sharpe} | "
                f"{_pct(m.expense_ratio, 3)} |"
            )
        lines.append("")
        top = plan.ranking[0]
        lines.append(f"1位 {top.metrics.name} のスコア内訳:")
        lines.append("")
        for key, value in sorted(top.contributions.items(), key=lambda kv: -abs(kv[1])):
            lines.append(f"- `{key}`: {value:+.3f}")
        lines.append("")
    else:
        lines.append("評価できたファンドが無かった。")
        lines.append("")

    if plan.excluded:
        lines.append("## 評価対象外")
        lines.append("")
        for item in plan.excluded:
            lines.append(f"- {item.fund.name} ({item.fund.code}): {item.reason}")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(
        "このレポートは公開されている基準価額から機械的に算出した案であり、"
        "投資助言ではない。発注・積立設定の変更は自分で確認して行うこと。"
        "過去の騰落率は将来の成績を保証しない。"
    )
    lines.append("")
    return "\n".join(lines)


def to_console(config: Config, plan: MonthlyPlan) -> str:
    """端末向けの短い要約."""
    lines = [f"=== つみたてプラン {plan.as_of:%Y-%m-%d} ==="]
    for a in plan.allocations:
        lines.append(f"  {a.fund.name:<40} {a.amount:>9,}円  (スコア {a.score:+.3f})")
    lines.append(f"  {'合計':<40} {plan.total_amount:>9,}円")
    lines.append(f"  楽天銀行から動かす金額: {plan.funding_amount:,}円 "
                 f"[{FUNDING_METHODS[config.funding_method]}]")
    if plan.changed_from_previous:
        lines.append("  ** 前回から積立先が変わっている。楽天証券の積立設定を変更すること。 **")
    for note in plan.notes:
        lines.append(f"  注意: {note}")
    for item in plan.excluded:
        lines.append(f"  対象外: {item.fund.code}: {item.reason}")
    return "\n".join(lines)
