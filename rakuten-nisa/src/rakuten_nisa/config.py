"""設定ファイル(YAML)の読み込みと既定値の埋め込み.

文字列中の ``${ENV_NAME}`` は環境変数に置き換える。Webhook URL のような
秘密をリポジトリに置かずに済ませるため。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .allocator import AllocationPolicy
from .ranker import DEFAULT_WEIGHTS

ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

FUNDING_METHODS = {
    "money_bridge": "マネーブリッジの自動入出金(スイープ)で楽天銀行から自動入金",
    "rakuten_cash": "楽天キャッシュ決済(楽天銀行から楽天キャッシュへ自動チャージ)",
    "rakuten_card": "楽天カードクレジット決済(証券口座への入金は不要)",
    "manual": "手動入金",
}


class ConfigError(Exception):
    pass


def _expand(value: Any) -> Any:
    if isinstance(value, str):
        return ENV_PATTERN.sub(lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, dict):
        return {k: _expand(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand(v) for v in value]
    return value


@dataclass
class Config:
    funds: list[dict]
    monthly_amount: int = 100_000
    funding_method: str = "money_bridge"
    securities_balance: int = 0
    """すでに証券口座にある残高(円)。入金必要額の計算で差し引く。"""

    risk_free_rate: float = 0.0
    min_history_months: int = 12
    windows: tuple[int, ...] = (1, 3, 6, 12, 36)
    weights: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    policy: AllocationPolicy = field(default_factory=AllocationPolicy)
    state_file: Path = Path("state.json")
    report_dir: Path = Path("reports")
    webhook_url: str = ""
    dashboard_url: str = ""
    """通知に載せるダッシュボードのURL。押せば承認画面に飛べるようにする。"""

    securities_url: str = "https://www.rakuten-sec.co.jp/"
    bank_url: str = "https://www.rakuten-bank.co.jp/"
    """承認画面から開く楽天のページ。深いURLは変わるので、自分のブックマークを
    設定に書けるようにしてある。"""

    host: str = "127.0.0.1"
    port: int = 8765
    access_key: str = ""
    """LAN に開くときの合言葉。127.0.0.1 以外で待ち受けるなら必須。"""

    def validate_server_exposure(self) -> None:
        """LAN に開くなら合言葉を必須にする.

        承認は年間枠を消費する操作で、画面にはトークンが埋め込まれている。
        つまり画面が見えた時点で承認できてしまうので、同じネットワークに
        いる誰かに素で見せるわけにはいかない。
        """
        if not is_exposed(self.host):
            return
        if not self.access_key:
            raise ConfigError(
                f"server.host が {self.host} で、このマシンの外からも届く設定になっている。"
                "その場合は server.access_key を設定すること"
                "(環境変数から渡すのが望ましい)。"
            )
        if len(self.access_key) < MIN_ACCESS_KEY_LENGTH:
            raise ConfigError(
                f"server.access_key が短すぎる({len(self.access_key)}文字)。"
                f"{MIN_ACCESS_KEY_LENGTH}文字以上にすること。"
                "例: python3 -c \"import secrets; print(secrets.token_urlsafe(24))\""
            )

    def validate(self) -> None:
        if not self.funds:
            raise ConfigError("funds が空。候補ファンドを最低1本は書くこと。")
        if self.funding_method not in FUNDING_METHODS:
            raise ConfigError(
                f"funding.method が不正: {self.funding_method}"
                f"(使えるのは {', '.join(FUNDING_METHODS)})"
            )
        if self.monthly_amount <= 0:
            raise ConfigError("budget.monthly_amount は正の数であること。")
        if not 1 <= self.port <= 65535:
            raise ConfigError(f"server.port が範囲外: {self.port}")
        self.validate_server_exposure()
        codes = [f.get("code") for f in self.funds]
        if len(set(codes)) != len(codes):
            raise ConfigError(f"funds の code が重複している: {codes}")
        for fund in self.funds:
            for required in ("code", "source"):
                if required not in fund:
                    raise ConfigError(f"funds の各要素には {required} が必要: {fund}")


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", ""}

MIN_ACCESS_KEY_LENGTH = 12


def is_exposed(host: str) -> bool:
    """このマシンの外から届くアドレスで待ち受けるかどうか."""
    return host not in LOOPBACK_HOSTS


def load(path: str | Path) -> Config:
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"設定ファイルが無い: {p}")
    raw = _expand(yaml.safe_load(p.read_text(encoding="utf-8")) or {})

    budget = raw.get("budget", {})
    funding = raw.get("funding", {})
    scoring = raw.get("scoring", {})
    allocation = raw.get("allocation", {})
    report = raw.get("report", {})
    notify = raw.get("notify", {})
    links = raw.get("links", {})
    server = raw.get("server", {})

    policy = AllocationPolicy(
        strategy=allocation.get("strategy", "top1"),
        top_n=int(allocation.get("top_n", 1)),
        monthly_budget=int(budget.get("monthly_amount", 100_000)),
        min_score_improvement=float(allocation.get("min_score_improvement", 0.0)),
        max_switches_per_year=allocation.get("max_switches_per_year"),
        max_weight=float(allocation.get("max_weight", 1.0)),
    )

    config = Config(
        funds=raw.get("funds", []),
        monthly_amount=policy.monthly_budget,
        funding_method=funding.get("method", "money_bridge"),
        securities_balance=int(funding.get("securities_balance", 0)),
        risk_free_rate=float(scoring.get("risk_free_rate", 0.0)),
        min_history_months=int(scoring.get("min_history_months", 12)),
        windows=tuple(scoring.get("windows", (1, 3, 6, 12, 36))),
        weights=dict(scoring.get("weights") or DEFAULT_WEIGHTS),
        policy=policy,
        state_file=Path(raw.get("state_file", "state.json")),
        report_dir=Path(report.get("output_dir", "reports")),
        webhook_url=notify.get("webhook_url", ""),
        dashboard_url=notify.get("dashboard_url", ""),
        securities_url=links.get("securities_url", "https://www.rakuten-sec.co.jp/"),
        bank_url=links.get("bank_url", "https://www.rakuten-bank.co.jp/"),
        host=server.get("host", "127.0.0.1"),
        port=int(server.get("port", 8765)),
        access_key=str(server.get("access_key", "") or ""),
    )
    config.validate()
    return config
