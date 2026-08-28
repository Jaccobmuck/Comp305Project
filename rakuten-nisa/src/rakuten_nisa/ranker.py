"""指標を1つのスコアにまとめ、ファンドを順位づけする.

「一番伸び率のいいもの」を素朴にリターンだけで選ぶと、単に直近で
一番荒れていたファンドを掴みに行くことが多い。そこでリターンに加えて
ボラティリティ・最大下落率・信託報酬を減点項として同じ土俵に載せ、
候補群のなかでの相対評価(zスコア)を重み付き合計する。

重み付けは設定ファイルで丸ごと差し替えられる。リターンだけで選びたい
場合は scoring.weights を {"return_12m": 1.0} にすればよい。
"""

from __future__ import annotations

import math

from .models import Excluded, Fund, FundMetrics, RankedFund
from . import metrics as metrics_mod

DEFAULT_WEIGHTS: dict[str, float] = {
    "return_12m": 0.40,
    "return_6m": 0.20,
    "return_3m": 0.10,
    "sharpe": 0.30,
    "volatility": -0.15,
    "max_drawdown": 0.15,
    "expense_ratio": -0.10,
}
"""既定の重み。max_drawdown は負値(-0.3 など)で入るので、
浅い下落ほど値が大きい = 正の重みで「減点」になる。"""


def _zscores(values: dict[str, float]) -> dict[str, float]:
    """候補間の相対位置。ばらつきが無いときは全員0にする。"""
    if not values:
        return {}
    nums = list(values.values())
    mean = sum(nums) / len(nums)
    if len(nums) < 2:
        return {k: 0.0 for k in values}
    var = sum((v - mean) ** 2 for v in nums) / (len(nums) - 1)
    sd = math.sqrt(var)
    if sd < 1e-12:
        return {k: 0.0 for k in values}
    return {k: (v - mean) / sd for k, v in values.items()}


def rank(
    funds: list[Fund],
    weights: dict[str, float] | None = None,
    min_history_months: int = 12,
    risk_free_rate: float = 0.0,
    windows: tuple[int, ...] = (1, 3, 6, 12, 36),
) -> tuple[list[RankedFund], list[Excluded]]:
    """候補を評価してスコア降順のランキングと除外リストを返す."""
    weights = weights or DEFAULT_WEIGHTS
    required_days = int(min_history_months * metrics_mod.DAYS_PER_MONTH) - 5

    computed: list[tuple[Fund, FundMetrics]] = []
    excluded: list[Excluded] = []

    for fund in funds:
        days = metrics_mod.history_days(fund)
        if days < required_days:
            excluded.append(
                Excluded(fund, f"運用期間が短い(実績 {days} 日 < 必要 {required_days} 日)")
            )
            continue
        try:
            computed.append((fund, metrics_mod.compute(fund, windows, risk_free_rate)))
        except metrics_mod.InsufficientHistory as exc:
            excluded.append(Excluded(fund, str(exc)))

    if not computed:
        return [], excluded

    # 必須指標(重みが付いている指標)が欠けているものは比較できないので外す。
    usable: list[tuple[Fund, FundMetrics]] = []
    for fund, m in computed:
        missing = [key for key in weights if m.get(key) is None]
        if missing:
            excluded.append(Excluded(fund, f"指標を計算できない: {', '.join(missing)}"))
            continue
        usable.append((fund, m))

    if not usable:
        return [], excluded

    # 指標ごとに候補全体でzスコア化してから重みを掛ける。
    per_metric_z: dict[str, dict[str, float]] = {}
    for key in weights:
        raw = {m.code: float(m.get(key)) for _, m in usable}  # type: ignore[arg-type]
        per_metric_z[key] = _zscores(raw)

    ranked: list[RankedFund] = []
    for fund, m in usable:
        contributions = {
            key: weights[key] * per_metric_z[key][m.code] for key in weights
        }
        ranked.append(
            RankedFund(
                fund=fund,
                metrics=m,
                score=sum(contributions.values()),
                contributions=contributions,
            )
        )

    ranked.sort(key=lambda r: (-r.score, r.fund.code))
    return ranked, excluded
