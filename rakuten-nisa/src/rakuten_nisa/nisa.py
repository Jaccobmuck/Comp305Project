"""NISA(2024年開始の新制度)と楽天証券の積立にかかる制約."""

from __future__ import annotations

from dataclasses import dataclass

TSUMITATE_ANNUAL_LIMIT = 1_200_000
"""つみたて投資枠の年間上限(円)。月あたりに均すと10万円。"""

GROWTH_ANNUAL_LIMIT = 2_400_000
"""成長投資枠の年間上限(円)。"""

TOTAL_ANNUAL_LIMIT = TSUMITATE_ANNUAL_LIMIT + GROWTH_ANNUAL_LIMIT

LIFETIME_LIMIT = 18_000_000
"""生涯非課税保有限度額(簿価残高、円)。うち成長投資枠は 1,200 万円まで。"""

LIFETIME_GROWTH_LIMIT = 12_000_000

MIN_ORDER_AMOUNT = 100
"""楽天証券の投信積立の最低額(円)。"""

ORDER_UNIT = 100
"""積立金額の刻み(円)。"""

CARD_MONTHLY_LIMIT = 100_000
"""楽天カードクレジット決済の月額上限(円)。"""

CASH_MONTHLY_LIMIT = 50_000
"""楽天キャッシュ決済の月額上限(円)。"""


@dataclass
class QuotaCheck:
    quota: str
    requested: int
    allowed: int
    remaining_before: int
    capped: bool

    @property
    def message(self) -> str:
        if not self.capped:
            return f"{self.quota}: {self.allowed:,}円(年間残枠 {self.remaining_before:,}円)"
        return (
            f"{self.quota}: 年間残枠が {self.remaining_before:,}円 のため "
            f"{self.requested:,}円 -> {self.allowed:,}円 に減額した"
        )


def annual_limit(quota: str) -> int:
    if quota == "tsumitate":
        return TSUMITATE_ANNUAL_LIMIT
    if quota == "growth":
        return GROWTH_ANNUAL_LIMIT
    raise ValueError(f"未知のNISA枠: {quota}")


def clamp_to_quota(quota: str, requested: int, used_this_year: int) -> QuotaCheck:
    """年間枠の残りに合わせて発注額を切り詰める."""
    remaining = max(0, annual_limit(quota) - used_this_year)
    allowed = min(requested, remaining)
    allowed = round_to_unit(allowed)
    if allowed < MIN_ORDER_AMOUNT:
        allowed = 0
    return QuotaCheck(
        quota=quota,
        requested=requested,
        allowed=allowed,
        remaining_before=remaining,
        capped=allowed != requested,
    )


def round_to_unit(amount: int, unit: int = ORDER_UNIT) -> int:
    """発注できる刻みに切り捨てる."""
    if amount <= 0:
        return 0
    return (amount // unit) * unit
