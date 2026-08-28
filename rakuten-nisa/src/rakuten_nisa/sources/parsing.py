"""CSVの行を NavPoint に直す共通処理.

運用会社が出すCSVは、日付の書式・桁区切り・文字コードがまちまちなので
ここで吸収する。
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime

from ..models import NavPoint

DATE_FORMATS = ("%Y/%m/%d", "%Y-%m-%d", "%Y%m%d", "%Y年%m月%d日", "%m/%d/%Y")


class ParseError(Exception):
    pass


def parse_date(value: str) -> date:
    text = value.strip().strip('"')
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ParseError(f"日付として読めない値: {value!r}")


def parse_number(value: str) -> float:
    text = value.strip().strip('"').replace(",", "").replace("円", "")
    if text in ("", "-", "--", "―"):
        raise ParseError(f"数値が空: {value!r}")
    return float(text)


def _column_index(header: list[str], wanted: str | int) -> int:
    if isinstance(wanted, int):
        return wanted
    normalized = [h.strip().strip('"').lstrip("﻿") for h in header]
    if wanted in normalized:
        return normalized.index(wanted)
    raise ParseError(
        f"列 {wanted!r} が見つからない。ヘッダは {normalized} だった。"
    )


def parse_series(
    text: str,
    date_column: str | int = 0,
    nav_column: str | int = 1,
    has_header: bool = True,
    skip_rows: int = 0,
) -> list[NavPoint]:
    """CSV文字列から基準価額の時系列を作る(昇順、日付重複は後勝ち)."""
    rows = list(csv.reader(io.StringIO(text)))
    rows = rows[skip_rows:]
    if not rows:
        raise ParseError("CSVに行が無い")

    if has_header:
        header, rows = rows[0], rows[1:]
        date_idx = _column_index(header, date_column)
        nav_idx = _column_index(header, nav_column)
    else:
        if not isinstance(date_column, int) or not isinstance(nav_column, int):
            raise ParseError("ヘッダ無しのCSVでは列を番号で指定すること")
        date_idx, nav_idx = date_column, nav_column

    points: dict[date, float] = {}
    for row in rows:
        if len(row) <= max(date_idx, nav_idx):
            continue
        try:
            points[parse_date(row[date_idx])] = parse_number(row[nav_idx])
        except ParseError:
            # 注記行や合計行が混ざるCSVがあるので、読めない行は黙って飛ばす。
            continue

    if not points:
        raise ParseError("読み取れる行が1件も無かった。列指定と skip_rows を確認すること。")

    return [NavPoint(on=d, nav=points[d]) for d in sorted(points)]
