"""運用会社などが公開している基準価額CSVをHTTPで取得する.

取得したCSVはキャッシュに残す。相手のサーバに毎回取りに行かないためと、
実行日にリンク切れが起きていても直近の値で判断を続けられるようにするため。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from ..models import Fund
from . import parsing

DEFAULT_CACHE_DIR = Path(".cache/navs")
DEFAULT_TIMEOUT = 30


class HttpCsvSource:
    def __init__(self, cache_dir: Path | None = None) -> None:
        self.cache_dir = cache_dir or DEFAULT_CACHE_DIR

    def _cache_path(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
        return self.cache_dir / f"{digest}.csv"

    def fetch(self, url: str, encoding: str, timeout: int, use_cache: bool) -> str:
        cache_path = self._cache_path(url)
        try:
            import requests

            response = requests.get(
                url,
                timeout=timeout,
                headers={"User-Agent": "rakuten-nisa-planner/0.1 (+personal use)"},
            )
            response.raise_for_status()
            response.encoding = encoding
            text = response.text
            if use_cache:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                cache_path.write_text(text, encoding="utf-8")
            return text
        except Exception as exc:
            if use_cache and cache_path.exists():
                print(f"  取得に失敗したためキャッシュを使う({url}): {exc}")
                return cache_path.read_text(encoding="utf-8")
            raise

    def load(self, spec: dict) -> Fund:
        text = self.fetch(
            url=spec["url"],
            encoding=spec.get("encoding", "utf-8"),
            timeout=int(spec.get("timeout", DEFAULT_TIMEOUT)),
            use_cache=bool(spec.get("cache", True)),
        )
        series = parsing.parse_series(
            text,
            date_column=spec.get("date_column", 0),
            nav_column=spec.get("nav_column", 1),
            has_header=spec.get("has_header", True),
            skip_rows=spec.get("skip_rows", 0),
        )
        return Fund(
            code=spec["code"],
            name=spec.get("name", spec["code"]),
            quota=spec.get("quota", "tsumitate"),
            expense_ratio=float(spec.get("expense_ratio", 0.0)),
            series=series,
        )
