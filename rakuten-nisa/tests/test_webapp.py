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


class HttpTest(unittest.TestCase):
    """ルーティングとトークンの確認."""

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.config = sample_config(self.tmp.name)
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
            return err.code, json.loads(err.read().decode("utf-8"))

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


if __name__ == "__main__":
    unittest.main()
