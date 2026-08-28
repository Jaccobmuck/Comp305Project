"""コマンドライン入口.

    python -m rakuten_nisa plan   --config config.yaml
    python -m rakuten_nisa apply  --config config.yaml
    python -m rakuten_nisa rank   --config config.yaml
    python -m rakuten_nisa state  --config config.yaml
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime

from . import config as config_mod
from . import notify, planner, report, webapp
from . import state as state_mod


def _parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def _build(args) -> tuple[config_mod.Config, object]:
    config = config_mod.load(args.config)
    plan = planner.build_plan(config, today=args.on, verbose=not args.quiet)
    return config, plan


def cmd_plan(args) -> int:
    config, plan = _build(args)
    markdown = report.to_markdown(config, plan)

    if args.markdown:
        print(markdown)
    else:
        print()
        print(report.to_console(config, plan))

    if not args.no_report:
        path = notify.write_report(config.report_dir, plan, markdown)
        if not args.quiet:
            print(f"\nレポート: {path}")

    if args.notify and config.webhook_url:
        notify.post_webhook(config.webhook_url, plan, config.dashboard_url)

    return 0 if plan.allocations else 1


def cmd_apply(args) -> int:
    """プランを確定し、年間使用枠と積立先を state に書き込む."""
    config = config_mod.load(args.config)
    today = args.on or date.today()

    # 月1回の想定。同じ月に2回 apply すると年間使用枠を二重に数えてしまう。
    previous = state_mod.load(config.state_file)
    if previous.last_run and previous.last_run[:7] == today.strftime("%Y-%m") and not args.force:
        print(
            f"{previous.last_run} に今月分をすでに確定している。"
            "やり直すなら --force を付けること。",
            file=sys.stderr,
        )
        return 3

    plan = planner.build_plan(config, today=today, verbose=not args.quiet)
    markdown = report.to_markdown(config, plan)
    print()
    print(report.to_console(config, plan))

    if not plan.allocations:
        print("\n配分が空なので state は更新しない。")
        return 1

    notify.write_report(config.report_dir, plan, markdown)
    planner.commit_plan(config, plan)
    print(f"\nstate を更新した: {config.state_file}")

    if args.notify and config.webhook_url:
        notify.post_webhook(config.webhook_url, plan, config.dashboard_url)
    return 0


def cmd_notify(args) -> int:
    """資料を作って通知するだけ。確定はダッシュボードの承認ボタンで行う。

    定時実行(cron / GitHub Actions)から呼ぶのはこのコマンド。
    """
    config, plan = _build(args)
    markdown = report.to_markdown(config, plan)
    path = notify.write_report(config.report_dir, plan, markdown)
    print(f"レポート: {path}")

    if not config.webhook_url:
        print("notify.webhook_url が空。通知は送らず、レポートの保存だけ行った。")
        print()
        print(notify.build_message(plan, config.dashboard_url))
        return 0

    sent = notify.post_webhook(config.webhook_url, plan, config.dashboard_url)
    print("通知を送った。" if sent else "通知に失敗した。")
    return 0 if sent else 1


def cmd_serve(args) -> int:
    """承認ダッシュボードを立ち上げる."""
    config = config_mod.load(args.config)
    if args.lan:
        config.host = "0.0.0.0"
    if args.host:
        config.host = args.host
    if args.port:
        config.port = args.port
    if args.access_key:
        config.access_key = args.access_key
    webapp.serve(config, today=args.on)
    return 0


def cmd_rank(args) -> int:
    """配分を出さず、ランキングだけを見る."""
    config, plan = _build(args)
    print()
    print(f"{'#':>2}  {'ファンド':<38} {'スコア':>8} {'12か月':>9} {'ボラ':>8} {'最大下落':>9}")
    for i, r in enumerate(plan.ranking, start=1):
        m = r.metrics
        r12 = m.returns.get(12)
        print(
            f"{i:>2}  {m.name[:38]:<38} {r.score:>+8.3f} "
            f"{'-' if r12 is None else f'{r12*100:>8.2f}%'} "
            f"{'-' if m.volatility is None else f'{m.volatility*100:>7.2f}%'} "
            f"{'-' if m.max_drawdown is None else f'{m.max_drawdown*100:>8.2f}%'}"
        )
    for item in plan.excluded:
        print(f"    対象外 {item.fund.code}: {item.reason}")
    return 0


def cmd_state(args) -> int:
    config = config_mod.load(args.config)
    current = state_mod.load(config.state_file)
    print(f"状態ファイル: {config.state_file}")
    print(f"対象年: {current.year or '(未設定)'}")
    print(f"最終実行: {current.last_run or '(なし)'}")
    print("今年の使用枠:")
    for quota, used in sorted(current.used_by_quota.items()) or []:
        print(f"  {quota}: {used:,}円")
    if not current.used_by_quota:
        print("  (なし)")
    print("現在の積立設定:")
    for code, amount in sorted(current.current_allocation.items()):
        print(f"  {code}: {amount:,}円/月")
    if not current.current_allocation:
        print("  (なし)")
    print(f"乗り換え履歴: {len(current.switches)}件")
    for record in current.switches[-5:]:
        print(f"  {record.on}: {record.from_code or '(新規)'} -> {record.to_code}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rakuten_nisa",
        description="楽天証券つみたてNISAの月次プランを作る",
    )
    parser.add_argument("--config", default="config.yaml", help="設定ファイル (既定: config.yaml)")
    parser.add_argument("--on", type=_parse_date, default=None, help="基準日 YYYY-MM-DD (検証用)")
    parser.add_argument("--quiet", action="store_true", help="進捗表示を省く")
    sub = parser.add_subparsers(dest="command", required=True)

    p_plan = sub.add_parser("plan", help="プランを作って表示する(stateは更新しない)")
    p_plan.add_argument("--markdown", action="store_true", help="Markdownをそのまま出す")
    p_plan.add_argument("--no-report", action="store_true", help="レポートファイルを書かない")
    p_plan.add_argument("--notify", action="store_true", help="Webhookにも送る")
    p_plan.set_defaults(func=cmd_plan)

    p_apply = sub.add_parser("apply", help="プランを確定してstateを更新する")
    p_apply.add_argument("--notify", action="store_true", help="Webhookにも送る")
    p_apply.add_argument("--force", action="store_true", help="同月に再実行する")
    p_apply.set_defaults(func=cmd_apply)

    p_notify = sub.add_parser(
        "notify", help="資料を作って通知する(定時実行用。stateは更新しない)"
    )
    p_notify.set_defaults(func=cmd_notify)

    p_serve = sub.add_parser("serve", help="承認ダッシュボードを立ち上げる")
    p_serve.add_argument("--host", default=None, help="待ち受けアドレス(既定 127.0.0.1)")
    p_serve.add_argument("--port", type=int, default=None, help="待ち受けポート(既定 8765)")
    p_serve.add_argument(
        "--lan",
        action="store_true",
        help="同じネットワークのスマホなどからも開けるようにする(合言葉が必須)",
    )
    p_serve.add_argument(
        "--access-key",
        default=None,
        help="LANに開くときの合言葉。設定ファイルの server.access_key より優先する",
    )
    p_serve.set_defaults(func=cmd_serve)

    p_rank = sub.add_parser("rank", help="ランキングだけを見る")
    p_rank.set_defaults(func=cmd_rank)

    p_state = sub.add_parser("state", help="保存されている状態を見る")
    p_state.set_defaults(func=cmd_state)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except config_mod.ConfigError as exc:
        print(f"設定エラー: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
