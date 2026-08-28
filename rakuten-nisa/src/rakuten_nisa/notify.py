"""レポートの送り先(ファイル保存とWebhook)."""

from __future__ import annotations

from pathlib import Path

from . import rationale as rationale_mod
from .models import MonthlyPlan

MAX_WEBHOOK_CHARS = 3500
"""Slack のメッセージ長に収まる範囲。溢れる分はダッシュボードで読む。"""


def write_report(directory: Path, plan: MonthlyPlan, markdown: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{plan.as_of:%Y-%m}.md"
    path.write_text(markdown, encoding="utf-8")
    return path


def build_message(plan: MonthlyPlan, dashboard_url: str = "") -> str:
    """定時通知の本文。読んだだけで承認の可否を判断できる量にする."""
    brief = rationale_mod.build(plan)
    headline = "積立先の変更あり" if plan.changed_from_previous else "積立先の変更なし"

    body = rationale_mod.to_text(brief)
    if len(body) > MAX_WEBHOOK_CHARS:
        body = body[:MAX_WEBHOOK_CHARS] + "\n…(以下はダッシュボードで)"

    lines = [f"*つみたてプラン {plan.as_of:%Y-%m}* — {headline}", "```", body, "```"]
    if dashboard_url:
        lines.append(f"内容を確認して承認する: {dashboard_url}")
    return "\n".join(lines)


def post_webhook(url: str, plan: MonthlyPlan, dashboard_url: str = "") -> bool:
    """Slack互換のWebhookへ資料を投げる。失敗しても例外は投げない."""
    if not url:
        return False
    try:
        import requests

        response = requests.post(
            url,
            json={"text": build_message(plan, dashboard_url)},
            timeout=15,
        )
        response.raise_for_status()
        return True
    except Exception as exc:
        print(f"Webhook通知に失敗した: {exc}")
        return False
