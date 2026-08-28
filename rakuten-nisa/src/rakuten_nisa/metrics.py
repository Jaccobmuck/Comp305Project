"""基準価額の時系列から評価指標を計算する.

numpy を使わず標準ライブラリだけで完結させている。1本あたり数千点の
日次データしか扱わないので、速度より依存の少なさを優先した。

このモジュールの関数はどれも ``list[NavPoint]`` が日付の昇順に
並んでいることを前提にする(``Fund.sorted_series()`` を通すこと)。
"""

from __future__ import annotations

import math
from datetime import date, timedelta

from .models import Fund, FundMetrics, NavPoint

TRADING_DAYS_PER_YEAR = 252
DAYS_PER_MONTH = 365.25 / 12


class InsufficientHistory(Exception):
    """指標を計算するにはデータ点が足りない."""


def _nav_on_or_before(series: list[NavPoint], target: date) -> NavPoint | None:
    """target 以前で最も新しい点を返す。series は日付昇順であること。"""
    candidate = None
    for point in series:
        if point.on <= target:
            candidate = point
        else:
            break
    return candidate


MAX_GAP_DAYS = 15
"""起点として許容するズレ。連休や欠測はまたぐが、
何か月も古い値を「6か月前の基準価額」として使ってしまわないための上限。"""


def total_return(
    series: list[NavPoint], months: int, max_gap_days: int = MAX_GAP_DAYS
) -> float | None:
    """直近から months か月さかのぼった時点との騰落率.

    起点にできる点が無い(データが始まる前、あるいは近くに点が無い)場合は
    None を返す。歯抜けのデータで見かけ上のリターンを作らないため。
    """
    if len(series) < 2:
        return None
    end = series[-1]
    start_target = end.on - timedelta(days=round(months * DAYS_PER_MONTH))
    start = _nav_on_or_before(series, start_target)
    if start is None or start.nav <= 0 or start.on == end.on:
        return None
    if (start_target - start.on).days > max_gap_days:
        return None
    return end.nav / start.nav - 1.0


def cagr(series: list[NavPoint]) -> float | None:
    """全期間の年率換算リターン."""
    if len(series) < 2:
        return None
    start, end = series[0], series[-1]
    days = (end.on - start.on).days
    if days <= 0 or start.nav <= 0:
        return None
    years = days / 365.25
    return (end.nav / start.nav) ** (1.0 / years) - 1.0


def daily_log_returns(series: list[NavPoint]) -> list[float]:
    out: list[float] = []
    for prev, cur in zip(series, series[1:]):
        if prev.nav > 0 and cur.nav > 0:
            out.append(math.log(cur.nav / prev.nav))
    return out


def volatility(series: list[NavPoint]) -> float | None:
    """日次対数リターンの標準偏差を年率換算したもの(標本標準偏差)."""
    rets = daily_log_returns(series)
    if len(rets) < 2:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(TRADING_DAYS_PER_YEAR)


def sharpe(series: list[NavPoint], risk_free_rate: float = 0.0) -> float | None:
    """年率リターンをボラティリティで割ったもの。無リスク金利は年率の小数で渡す。"""
    growth = cagr(series)
    vol = volatility(series)
    # 一直線に上がるだけの合成データなどでボラがほぼ0になると
    # シャープレシオが発散するので、そこは計算不能として扱う。
    if growth is None or vol is None or vol < 1e-9:
        return None
    return (growth - risk_free_rate) / vol


def max_drawdown(series: list[NavPoint]) -> float | None:
    """最大下落率。-0.32 のように負の値で返す。"""
    if len(series) < 2:
        return None
    peak = series[0].nav
    worst = 0.0
    for point in series:
        if point.nav > peak:
            peak = point.nav
        if peak > 0:
            worst = min(worst, point.nav / peak - 1.0)
    return worst


def compute(
    fund: Fund,
    windows: tuple[int, ...] = (1, 3, 6, 12, 36),
    risk_free_rate: float = 0.0,
) -> FundMetrics:
    """1本のファンドの指標をまとめて計算する."""
    series = fund.sorted_series()
    if len(series) < 2:
        raise InsufficientHistory(f"{fund.code}: データ点が {len(series)} 件しかない")

    returns: dict[int, float] = {}
    for months in windows:
        value = total_return(series, months)
        if value is not None:
            returns[months] = value

    return FundMetrics(
        code=fund.code,
        name=fund.name,
        as_of=series[-1].on,
        observations=len(series),
        returns=returns,
        cagr=cagr(series),
        volatility=volatility(series),
        sharpe=sharpe(series, risk_free_rate),
        max_drawdown=max_drawdown(series),
        expense_ratio=fund.expense_ratio,
    )


def history_days(fund: Fund) -> int:
    series = fund.sorted_series()
    if len(series) < 2:
        return 0
    return (series[-1].on - series[0].on).days
