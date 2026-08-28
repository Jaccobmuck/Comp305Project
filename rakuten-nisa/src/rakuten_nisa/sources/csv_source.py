"""手元に置いたCSVから読む."""

from __future__ import annotations

from pathlib import Path

from ..models import Fund
from . import parsing


class CsvSource:
    def load(self, spec: dict) -> Fund:
        path = Path(spec["path"]).expanduser()
        text = path.read_text(encoding=spec.get("encoding", "utf-8"))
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
