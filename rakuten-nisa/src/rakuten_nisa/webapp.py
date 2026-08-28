"""承認ダッシュボードのHTTPサーバ.

標準ライブラリの http.server だけで動かす。お金の判断に使う画面なので、
依存を増やして更新に追われるより、動く部分を小さく保つほうを選んだ。

できること
    - その月のプランと「なぜそこなのか」の資料を表示する
    - 過去の積立先の変遷・投資額・スコアをグラフで見る
    - 「このプランで確定する」ボタンで apply 相当を実行する

できないこと
    - 銀行送金そのもの。公開APIが無いため、資金移動は楽天の自動入出金
      (スイープ)や自動積立に任せる。この画面は判断と記録を担当する。
"""

from __future__ import annotations

import json
import math
import secrets
import threading
from datetime import date
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import nisa, planner, rationale, report
from . import state as state_mod
from .config import FUNDING_METHODS, Config
from .models import MonthlyPlan

WEB_DIR = Path(__file__).parent / "web"

STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}

NAV_SAMPLE_POINTS = 160
"""グラフ用に基準価額を間引く点数。全点送っても画面上は潰れて読めない。"""


class ApprovalState:
    """サーバが1つだけ持つ可変状態.

    プランの生成は数百ミリ秒かかるので毎リクエスト作り直さず、
    承認したときと明示的な再計算のときだけ組み立て直す。
    """

    def __init__(self, config: Config, today: date | None = None) -> None:
        self.config = config
        self.today = today
        self.token = secrets.token_urlsafe(24)
        self._lock = threading.Lock()
        self._plan: MonthlyPlan | None = None

    def plan(self, rebuild: bool = False) -> MonthlyPlan:
        with self._lock:
            if self._plan is None or rebuild:
                self._plan = planner.build_plan(
                    self.config, today=self.today, verbose=False
                )
            return self._plan

    def approve(self) -> tuple[bool, str]:
        """承認して確定する。(成功したか, メッセージ)を返す."""
        with self._lock:
            plan = self._plan or planner.build_plan(
                self.config, today=self.today, verbose=False
            )
            if not plan.allocations:
                return False, "配分が空のため確定できない。"

            month = plan.as_of.strftime("%Y-%m")
            current = state_mod.load(self.config.state_file)
            if current.find_month(month) is not None:
                return False, f"{month} はすでに確定済み。"

            markdown = report.to_markdown(self.config, plan)
            from . import notify

            notify.write_report(self.config.report_dir, plan, markdown)
            planner.commit_plan(self.config, plan)
            self._plan = planner.build_plan(self.config, today=self.today, verbose=False)
            return True, f"{month} 分を確定した。"


def _metrics_payload(metrics) -> dict:
    return {
        "return_1m": metrics.returns.get(1),
        "return_3m": metrics.returns.get(3),
        "return_6m": metrics.returns.get(6),
        "return_12m": metrics.returns.get(12),
        "return_36m": metrics.returns.get(36),
        "cagr": metrics.cagr,
        "volatility": metrics.volatility,
        "sharpe": metrics.sharpe,
        "max_drawdown": metrics.max_drawdown,
        "expense_ratio": metrics.expense_ratio,
        "observations": metrics.observations,
        "as_of": metrics.as_of.isoformat(),
    }


def overview(app: ApprovalState, rebuild: bool = False) -> dict:
    """画面が必要とするものを1回のリクエストでまとめて返す."""
    config = app.config
    plan = app.plan(rebuild)
    brief = rationale.build(plan)
    current = state_mod.load(config.state_file)
    month = plan.as_of.strftime("%Y-%m")

    return {
        "as_of": plan.as_of.isoformat(),
        "month": month,
        "approved": current.find_month(month) is not None,
        "budget": config.monthly_amount,
        "brief": {
            "headline": brief.headline,
            "funding_line": brief.funding_line,
            "runner_up": brief.runner_up,
            "cautions": brief.cautions,
            "picks": [
                {
                    "code": p.code,
                    "name": p.name,
                    "amount": p.amount,
                    "reasons": p.reasons,
                    "cautions": p.cautions,
                }
                for p in brief.picks
            ],
        },
        "plan": {
            "total": plan.total_amount,
            "funding": plan.funding_amount,
            "changed": plan.changed_from_previous,
            "funding_method": config.funding_method,
            "funding_label": FUNDING_METHODS[config.funding_method],
            "funding_steps": report.funding_steps(config, plan),
            "allocations": [
                {
                    "code": a.fund.code,
                    "name": a.fund.name,
                    "amount": a.amount,
                    "share": a.share,
                    "score": a.score,
                    "quota": a.fund.quota,
                }
                for a in plan.allocations
            ],
        },
        "ranking": [
            {
                "code": r.fund.code,
                "name": r.fund.name,
                "score": r.score,
                "quota": r.fund.quota,
                "metrics": _metrics_payload(r.metrics),
                "contributions": r.contributions,
            }
            for r in plan.ranking
        ],
        "excluded": [
            {"code": e.fund.code, "name": e.fund.name, "reason": e.reason}
            for e in plan.excluded
        ],
        "state": {
            "year": current.year,
            "used_by_quota": current.used_by_quota,
            "current_allocation": current.current_allocation,
            "last_run": current.last_run,
            "limits": {
                "tsumitate": nisa.TSUMITATE_ANNUAL_LIMIT,
                "growth": nisa.GROWTH_ANNUAL_LIMIT,
            },
        },
        "history": [
            {
                "on": h.on,
                "month": h.month,
                "total": h.total,
                "funding": h.funding,
                "changed": h.changed,
                "allocations": h.allocations,
                "scores": h.scores,
                "names": h.names,
                "quota_used": h.quota_used,
            }
            for h in current.history
        ],
        "switches": [
            {"on": s.on, "from": s.from_code, "to": s.to_code, "reason": s.reason}
            for s in current.switches
        ],
        "links": {"securities": config.securities_url, "bank": config.bank_url},
    }


def navs(app: ApprovalState) -> dict:
    """基準価額の推移。始点を100に揃えて比較できるようにする."""
    funds, _ = planner.load_funds(
        app.config, verbose=False, as_of=app.today or date.today()
    )
    out = []
    for fund in funds:
        series = fund.sorted_series()
        if not series:
            continue
        step = max(1, math.ceil(len(series) / NAV_SAMPLE_POINTS))
        sampled = series[::step]
        if sampled[-1].on != series[-1].on:
            sampled.append(series[-1])
        base = sampled[0].nav or 1.0
        out.append(
            {
                "code": fund.code,
                "name": fund.name,
                "points": [
                    {"on": p.on.isoformat(), "indexed": round(p.nav / base * 100, 3)}
                    for p in sampled
                ],
            }
        )
    return {"funds": out}


class Handler(BaseHTTPRequestHandler):
    server_version = "rakuten-nisa"

    def __init__(self, app: ApprovalState, *args, **kwargs) -> None:
        self.app = app
        super().__init__(*args, **kwargs)

    # 既定のアクセスログは端末を埋めるだけなので黙らせる。
    def log_message(self, fmt: str, *args) -> None:
        pass

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802 (http.server の規約)
        path = self.path.split("?", 1)[0]

        if path == "/favicon.ico":
            # 用意していないので、404 を出さずに「中身なし」で返す。
            self.send_response(204)
            self.end_headers()
            return

        if path in STATIC_FILES:
            filename, content_type = STATIC_FILES[path]
            text = (WEB_DIR / filename).read_text(encoding="utf-8")
            if filename == "index.html":
                # 承認は状態を変える操作なので、画面が持つトークンを添えた
                # リクエストだけ受け付ける。他サイトからは値を読めない。
                text = text.replace("{{APPROVE_TOKEN}}", self.app.token)
            return self._send(200, text.encode("utf-8"), content_type)

        if path == "/api/overview":
            rebuild = "refresh=1" in self.path
            return self._json(200, overview(self.app, rebuild=rebuild))

        if path == "/api/navs":
            return self._json(200, navs(self.app))

        if path == "/api/report.md":
            markdown = report.to_markdown(self.app.config, self.app.plan())
            return self._send(200, markdown.encode("utf-8"), "text/markdown; charset=utf-8")

        return self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path != "/api/approve":
            return self._json(404, {"error": "not found"})

        if self.headers.get("X-Approve-Token") != self.app.token:
            return self._json(403, {"error": "トークンが違う。画面を再読み込みすること。"})

        ok, message = self.app.approve()
        return self._json(200 if ok else 409, {"ok": ok, "message": message})


def serve(config: Config, today: date | None = None) -> None:
    app = ApprovalState(config, today)
    handler = partial(Handler, app)
    with ThreadingHTTPServer((config.host, config.port), handler) as httpd:
        url = f"http://{config.host}:{config.port}/"
        print(f"承認ダッシュボード: {url}")
        print("停止するには Ctrl-C")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n停止した。")
