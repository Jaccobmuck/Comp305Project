"""レポートの送り先(ファイル保存とWebhook)."""

from __future__ import annotations

from pathlib import Path

from .models import MonthlyPlan


def write_report(directory: Path, plan: MonthlyPlan, markdown: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{plan.as_of:%Y-%m}.md"
    path.write_text(markdown, encoding="utf-8")
    return path


def post_webhook(url: str, plan: MonthlyPlan, summary: str) -> bool:
    """Slack互換のWebhookへ要約を投げる。失敗しても例外は投げない."""
    if not url:
        return False
    try:
        import requests

        headline = (
            "積立先の変更あり" if plan.changed_from_previous else "積立先の変更なし"
        )
        response = requests.post(
            url,
            json={"text": f"*つみたてプラン {plan.as_of:%Y-%m}* — {headline}\n```\n{summary}\n```"},
            timeout=15,
        )
        response.raise_for_status()
        return True
    except Exception as exc:
        print(f"Webhook通知に失敗した: {exc}")
        return False
