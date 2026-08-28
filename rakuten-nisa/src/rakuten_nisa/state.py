"""実行間で引き継ぐ状態(年内の使用枠・現在の積立先・乗り換え履歴).

JSON 1ファイルで持つ。DBを立てるほどの情報量ではないし、中身を人が
読んで確かめられることのほうが大事なため。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from datetime import date
from pathlib import Path


@dataclass
class SwitchRecord:
    on: str
    from_code: str | None
    to_code: str
    reason: str


@dataclass
class HistoryEntry:
    """確定した1か月分の記録。グラフはすべてこの積み重ねから描く."""

    on: str
    month: str
    total: int
    funding: int
    changed: bool
    allocations: dict[str, int] = field(default_factory=dict)
    scores: dict[str, float] = field(default_factory=dict)
    names: dict[str, str] = field(default_factory=dict)
    quota_used: dict[str, int] = field(default_factory=dict)
    """この月を確定した後の、年間使用枠の累計。"""


@dataclass
class State:
    year: int = 0
    used_by_quota: dict[str, int] = field(default_factory=dict)
    """NISA枠 -> 今年これまでに積み立てた金額(円)。"""

    current_allocation: dict[str, int] = field(default_factory=dict)
    """ファンドコード -> 現在設定している月額(円)。"""

    switches: list[SwitchRecord] = field(default_factory=list)
    history: list[HistoryEntry] = field(default_factory=list)
    last_run: str | None = None

    def used(self, quota: str) -> int:
        return int(self.used_by_quota.get(quota, 0))

    def switches_in_year(self, year: int) -> int:
        return sum(1 for s in self.switches if s.on.startswith(str(year)))

    def find_month(self, month: str) -> HistoryEntry | None:
        for entry in self.history:
            if entry.month == month:
                return entry
        return None

    def roll_over(self, today: date) -> None:
        """年が変わっていたら年間使用枠をリセットする."""
        if self.year != today.year:
            self.year = today.year
            self.used_by_quota = {}


def load(path: str | Path) -> State:
    p = Path(path)
    if not p.exists():
        return State()
    raw = json.loads(p.read_text(encoding="utf-8"))
    switches = [SwitchRecord(**s) for s in raw.pop("switches", [])]
    history = [HistoryEntry(**h) for h in raw.pop("history", [])]
    # 将来フィールドが増えた state を古いコードで読んでも落ちないようにする。
    known = {f.name for f in fields(State)}
    rest = {k: v for k, v in raw.items() if k in known}
    return State(switches=switches, history=history, **rest)


def save(path: str | Path, state: State) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = asdict(state)
    p.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
