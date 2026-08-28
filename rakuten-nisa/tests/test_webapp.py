"""承認ダッシュボードのAPI。実際にサーバを立てて叩く."""

import json
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

import helpers

from rakuten_nisa import config as config_mod, webapp
from rakuten_nisa.state import load as load_state

SAMPLE_CONFIG = helpers.ROOT / "config.sample.yaml"
TODAY = date(2026, 8, 28)


def sample_config(tmp: str):
    config = config_mod.load(SAMPLE_CONFIG)
    config.state_file = Path(tmp) / "state.json"
    config.report_dir = Path(tmp) / "reports"
    return config


class OverviewTest(unittest.TestCase):
    def test_画面が必要とするものが一度に揃う(self):
        with TemporaryDirectory() as tmp:
            app = webapp.ApprovalState(sample_config(tmp), TODAY)
            data = webapp.overview(app)

        for key in ("brief", "plan", "ranking", "state", "history", "links", "excluded"):
            self.assertIn(key, data)
        self.assertFalse(data["approved"])
        self.assertEqual(data["month"], "2026-08")
        self.assertEqual(data["plan"]["total"], 100_000)
        self.assertTrue(data["plan"]["funding_steps"])
        self.assertTrue(data["brief"]["picks"][0]["reasons"])

    def test_JSONとして送り出せる(self):
        with TemporaryDirectory() as tmp:
            app = webapp.ApprovalState(sample_config(tmp), TODAY)
            text = json.dumps(webapp.overview(app), ensure_ascii=False)
        self.assertIn("eMAXIS", text)

    def test_基準価額は間引いて返す(self):
        with TemporaryDirectory() as tmp:
            app = webapp.ApprovalState(sample_config(tmp), TODAY)
            data = webapp.navs(app)
        self.assertEqual(len(data["funds"]), 5)
        first = data["funds"][0]
        self.assertLessEqual(len(first["points"]), webapp.NAV_SAMPLE_POINTS + 1)
        self.assertAlmostEqual(first["points"][0]["indexed"], 100.0, places=3)

    def test_承認すると履歴が残り二度目は断られる(self):
        with TemporaryDirectory() as tmp:
            config = sample_config(tmp)
            app = webapp.ApprovalState(config, TODAY)

            ok, message = app.approve()
            self.assertTrue(ok, message)

            saved = load_state(config.state_file)
            self.assertEqual(len(saved.history), 1)
            self.assertEqual(saved.history[0].month, "2026-08")
            self.assertEqual(saved.used("tsumitate"), 100_000)
            self.assertTrue((config.report_dir / "2026-08.md").exists())

            again, message = app.approve()
            self.assertFalse(again)
            self.assertIn("確定済み", message)

            self.assertTrue(webapp.overview(app)["approved"])


class ServerMixin:
    """テストごとに実サーバを1つ立てる下ごしらえ."""

    ACCESS_KEY = ""

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.config = sample_config(self.tmp.name)
        self.config.access_key = self.ACCESS_KEY
        self.app = webapp.ApprovalState(self.config, TODAY)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), partial(webapp.Handler, self.app))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.tmp.cleanup()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def get(self, path):
        with urllib.request.urlopen(self.url(path), timeout=10) as res:
            return res.status, res.read().decode("utf-8")

    def post(self, path, headers=None):
        request = urllib.request.Request(
            self.url(path), method="POST", headers=headers or {}
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as res:
                return res.status, json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8")
            try:
                return err.code, json.loads(body)
            except ValueError:
                return err.code, {"body": body}

    def status_of(self, path, headers=None):
        request = urllib.request.Request(self.url(path), headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=10) as res:
                return res.status, res
        except urllib.error.HTTPError as err:
            return err.code, err


class HttpTest(ServerMixin, unittest.TestCase):
    """合言葉なし(ループバック)での、ルーティングとトークンの確認."""

    def test_画面とアセットが返る(self):
        status, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("承認ダッシュボード", body)
        self.assertIn(self.app.token, body)
        self.assertNotIn("{{APPROVE_TOKEN}}", body)

        for path, needle in (("/app.js", "colorFor"), ("/style.css", "--accent")):
            status, body = self.get(path)
            self.assertEqual(status, 200)
            self.assertIn(needle, body)

    def test_APIが返る(self):
        status, body = self.get("/api/overview")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["month"], "2026-08")

        status, body = self.get("/api/report.md")
        self.assertEqual(status, 200)
        self.assertIn("# つみたてプラン", body)

    def test_知らないパスは404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.get("/api/nope")
        self.assertEqual(ctx.exception.code, 404)

    def test_faviconは中身なしで返す(self):
        with urllib.request.urlopen(self.url("/favicon.ico"), timeout=10) as res:
            self.assertEqual(res.status, 204)

    def test_トークンが無ければ承認できない(self):
        status, payload = self.post("/api/approve")
        self.assertEqual(status, 403)
        self.assertFalse(load_state(self.config.state_file).history)

        status, payload = self.post("/api/approve", {"X-Approve-Token": "wrong-token"})
        self.assertEqual(status, 403)

    def test_トークンがあれば承認できる(self):
        status, payload = self.post("/api/approve", {"X-Approve-Token": self.app.token})
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(len(load_state(self.config.state_file).history), 1)

        # 同じ月の二度目は 409 で断る
        status, payload = self.post("/api/approve", {"X-Approve-Token": self.app.token})
        self.assertEqual(status, 409)
        self.assertFalse(payload["ok"])


class ExposureConfigTest(unittest.TestCase):
    """LAN に開くときの安全確認."""

    def _config(self, host, key=""):
        with TemporaryDirectory() as tmp:
            config = sample_config(tmp)
        config.host = host
        config.access_key = key
        return config

    def test_ループバックなら合言葉は要らない(self):
        for host in ("127.0.0.1", "localhost", "::1"):
            self._config(host).validate_server_exposure()

    def test_外から届く設定で合言葉が無ければ拒否する(self):
        for host in ("0.0.0.0", "192.168.1.10"):
            with self.assertRaises(config_mod.ConfigError) as ctx:
                self._config(host).validate_server_exposure()
            self.assertIn("access_key", str(ctx.exception))

    def test_短すぎる合言葉は拒否する(self):
        with self.assertRaises(config_mod.ConfigError):
            self._config("0.0.0.0", "short").validate_server_exposure()

    def test_十分な長さがあれば通す(self):
        self._config("0.0.0.0", "x" * 12).validate_server_exposure()

    def test_serveも起動前に確かめる(self):
        with self.assertRaises(config_mod.ConfigError):
            webapp.serve(self._config("0.0.0.0"), today=TODAY)


class AccessKeyTest(ServerMixin, unittest.TestCase):
    """合言葉つきで立てたときの入口."""

    KEY = "test-access-key-abcdef"
    ACCESS_KEY = KEY

    def _status(self, path, headers=None):
        return self.status_of(path, headers)

    def test_合言葉が無ければ入口で止まる(self):
        for path in ("/", "/app.js", "/api/overview", "/api/report.md"):
            status, res = self._status(path)
            self.assertEqual(status, 401, path)
            self.assertIn("合言葉", res.read().decode("utf-8"))

    def test_承認も止まる(self):
        status, payload = self.post("/api/approve", {"X-Approve-Token": self.app.token})
        self.assertEqual(status, 401)
        self.assertFalse(load_state(self.config.state_file).history)

    def test_間違った合言葉は通さない(self):
        status, _ = self._status(f"/?key={self.KEY}x")
        self.assertEqual(status, 401)
        status, _ = self._status("/", {"X-Access-Key": "not-the-right-key"})
        self.assertEqual(status, 401)

    def test_クエリで渡すと通りクッキーが返る(self):
        status, res = self._status(f"/?key={self.KEY}")
        self.assertEqual(status, 200)
        cookie = res.headers.get("Set-Cookie", "")
        self.assertIn(f"{webapp.COOKIE_NAME}={self.KEY}", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Lax", cookie)

    def test_クッキーでも通る(self):
        status, _ = self._status(
            "/api/overview", {"Cookie": f"{webapp.COOKIE_NAME}={self.KEY}"}
        )
        self.assertEqual(status, 200)

    def test_ヘッダでも通る(self):
        status, _ = self._status("/api/overview", {"X-Access-Key": self.KEY})
        self.assertEqual(status, 200)

    def test_合言葉つきなら承認できる(self):
        status, payload = self.post(
            "/api/approve",
            {"X-Approve-Token": self.app.token, "X-Access-Key": self.KEY},
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])

    def test_入力画面の見た目のためCSSだけは通す(self):
        status, _ = self._status("/style.css")
        self.assertEqual(status, 200)


class LanAddressTest(unittest.TestCase):
    def test_スマホから叩けるURLを出す(self):
        urls = webapp.lan_addresses(8765)
        for url in urls:
            self.assertTrue(url.startswith("http://"))
            self.assertTrue(url.endswith(":8765/"))


if __name__ == "__main__":
    unittest.main()
