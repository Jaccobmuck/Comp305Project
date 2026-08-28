"""テスト共通の下ごしらえ."""

from __future__ import annotations

import math
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rakuten_nisa.models import Fund, NavPoint  # noqa: E402


def series(
    start: date,
    days: int,
    daily_growth: float = 0.0,
    wobble: float = 0.0,
    start_nav: float = 10_000.0,
) -> list[NavPoint]:
    """決定的な基準価額列を作る。wobble は正弦波で上下させるだけの疑似ボラ."""
    out = []
    nav = start_nav
    for i in range(days):
        value = nav * (1 + daily_growth) ** i
        if wobble:
            value *= 1 + wobble * math.sin(i / 3.0)
        out.append(NavPoint(on=start + timedelta(days=i), nav=value))
    return out


def fund(code: str, **kwargs) -> Fund:
    kwargs.setdefault("name", code)
    kwargs.setdefault("series", series(date(2023, 1, 1), 900, 0.0003))
    return Fund(code=code, **kwargs)
