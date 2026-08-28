"""ドメインモデル."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class NavPoint:
    """ある日の基準価額(1万口あたり)."""

    on: date
    nav: float


@dataclass
class Fund:
    """積立候補のファンド1本."""

    code: str
    """識別子。協会コードでもISINでも、こちらで決めた任意の文字列でもよい。"""

    name: str
    quota: str = "tsumitate"
    """NISAのどの枠で買うか。'tsumitate'(つみたて投資枠) か 'growth'(成長投資枠)。"""

    expense_ratio: float = 0.0
    """信託報酬(年率、税込)。0.09341 %ではなく 0.0009341 のように小数で持つ。"""

    series: list[NavPoint] = field(default_factory=list)
    """基準価額の時系列(昇順)。分配金再投資ベースが取得できるならそちらを使う。"""

    def sorted_series(self) -> list[NavPoint]:
        return sorted(self.series, key=lambda p: p.on)


@dataclass
class FundMetrics:
    """1本のファンドについて計算した指標の束."""

    code: str
    name: str
    as_of: date
    observations: int
    returns: dict[int, float] = field(default_factory=dict)
    """期間(月) -> トータルリターン(小数)。例 {12: 0.184}"""

    cagr: float | None = None
    volatility: float | None = None
    sharpe: float | None = None
    max_drawdown: float | None = None
    expense_ratio: float = 0.0

    def get(self, key: str) -> float | None:
        """スコアリング設定の文字列キーから指標値を引く。

        'return_12m' / 'cagr' / 'volatility' / 'sharpe' / 'max_drawdown'
        / 'expense_ratio' に対応する。
        """
        if key.startswith("return_") and key.endswith("m"):
            months = int(key[len("return_") : -1])
            return self.returns.get(months)
        return getattr(self, key, None)


@dataclass
class RankedFund:
    """スコアリング後の1件."""

    fund: Fund
    metrics: FundMetrics
    score: float
    contributions: dict[str, float] = field(default_factory=dict)
    """指標キー -> スコアへの寄与。なぜこの順位なのかを説明するために持つ。"""


@dataclass
class Excluded:
    """ランキングから外したファンドとその理由."""

    fund: Fund
    reason: str


@dataclass
class Allocation:
    """1本あたりの積立配分."""

    fund: Fund
    amount: int
    """月額(円)。"""

    score: float
    share: float


@dataclass
class MonthlyPlan:
    """その月の実行プラン一式."""

    as_of: date
    allocations: list[Allocation]
    total_amount: int
    funding_amount: int
    """楽天銀行から楽天証券へ動かす必要がある金額(円)。"""

    ranking: list[RankedFund] = field(default_factory=list)
    excluded: list[Excluded] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    changed_from_previous: bool = False
