"""Unit tests cho Local Web UI server (`product_os.ui_server`)."""

import json
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from product_os.init_workspace import scaffold_workspace  # noqa: E402
from product_os.ui_server import make_handler  # noqa: E402


class TestLocalUiServer(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pos_ui_"))
        self.ws = self.tmp / ".product-os"
        scaffold_workspace(self.ws, copy=True)
        (self.ws / "config.yaml").write_text(
            "project:\n  name: UiTest\n  domain: ui.local\n", encoding="utf-8"
        )
        db = self.ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
        schema_sql = (self.ws / "07_ANALYTICS" / "schema.sql").read_text(encoding="utf-8")
        conn = sqlite3.connect(db)
        conn.executescript(schema_sql)
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('dataset_mode', 'real')")
        conn.close()

        self.token = "test-token-123"
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), make_handler(self.ws, self.token)
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _req(self, path: str, payload: dict | None = None) -> tuple[int, str]:
        url = f"http://127.0.0.1:{self.port}{path}"
        headers = {"X-ProductOS-Token": self.token}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
            req = urllib.request.Request(
                url, data=data, headers=headers, method="POST"
            )
        else:
            req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")

    def test_auth_required(self):
        url = f"http://127.0.0.1:{self.port}/api/overview"
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(url, timeout=5)
        self.assertEqual(ctx.exception.code, 401)

    def test_html_and_full_crud_flow(self):
        code, html = self._req(f"/?token={self.token}")
        self.assertEqual(code, 200)
        self.assertIn("Product OS - Workspace", html)

        code, ov_raw = self._req("/api/overview")
        self.assertEqual(code, 200)
        ov = json.loads(ov_raw)
        self.assertEqual(ov["context"]["project"]["name"], "UiTest")

        code, ins_raw = self._req(
            "/api/insights",
            {
                "pain_point": "Trang thanh toán tải chậm trên mobile",
                "feature_key": "checkout",
                "source": "support_ticket",
                "severity": 5,
            },
        )
        self.assertEqual(code, 201)
        ins = json.loads(ins_raw)

        code, dec_raw = self._req(
            "/api/decisions",
            {
                "decision_name": "Lazy-load ảnh trang checkout",
                "metric_name": "checkout_cvr",
                "baseline_val": 2.0,
                "target_val": 3.0,
                "review_date": "2026-12-31",
                "feature_key": "checkout",
                "insight_ids": [ins["id"]],
            },
        )
        self.assertEqual(code, 201)
        dec = json.loads(dec_raw)

        code, mem_raw = self._req("/api/memory?q=checkout&feature_key=checkout")
        self.assertEqual(code, 200)
        mem = json.loads(mem_raw)
        node_ids = {n["node_id"] for n in mem["seeds"] + mem["neighbors"]}
        self.assertIn(f"insight:{ins['id']}", node_ids)
        self.assertIn(f"decision:{dec['id']}", node_ids)

        code, close_raw = self._req(
            f"/api/decisions/{dec['id']}/close", {"actual_val": 3.4}
        )
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(close_raw)["status"], "ACHIEVED")


if __name__ == "__main__":
    unittest.main()
