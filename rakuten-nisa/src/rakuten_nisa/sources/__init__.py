"""基準価額データの取得口.

証券会社の口座にログインして値を取りに行くようなことはしない。
運用会社などが誰でもダウンロードできる形で公開している基準価額CSVと、
手元に置いたCSVだけを入力にする。
"""

from __future__ import annotations

from typing import Protocol

from ..models import Fund


class DataSource(Protocol):
    """設定1件からファンド1本を組み立てる."""

    def load(self, spec: dict) -> Fund: ...


def get(kind: str) -> DataSource:
    from .csv_source import CsvSource
    from .http_csv import HttpCsvSource

    sources: dict[str, DataSource] = {
        "csv": CsvSource(),
        "http_csv": HttpCsvSource(),
    }
    if kind not in sources:
        raise ValueError(
            f"未知のデータソース種別: {kind}(使えるのは {', '.join(sorted(sources))})"
        )
    return sources[kind]
