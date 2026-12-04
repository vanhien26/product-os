"""Integration test: workspace lifecycle Establishment -> Scan -> Loop.

Chạy thật các script kernel trong 1 workspace scaffold tạm:
  init_db -> seed fact rows -> check_data_contract -> check_project_state
  -> dashboard collect/build -> paid-organic overlap -> loop --audit
"""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(SRC / "product_os" / "kernel" / "scripts" / "lib"))

from product_os.init_workspace import scaffold_workspace  # noqa: E402
from product_os import ads_seo  # noqa: E402

KERNEL_SCRIPTS = SRC / "product_os" / "kernel" / "scripts"
INIT_DB = SRC / "product_os" / "kernel" / "07_ANALYTICS" / "init_db.py"


class TestWorkspaceLifecycle(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pos_integ_"))
        self.ws = self.tmp / ".product-os"
        scaffold_workspace(self.ws, copy=True)
        (self.ws / "config.yaml").write_text(
            "project:\n  name: IntegTest\n  domain: integ.local\n",
            encoding="utf-8")
        self.db = self.ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
        self.env = {**os.environ, "PRODUCT_OS_WORKSPACE": str(self.ws)}

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, script: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(script), *args],
            env=self.env, capture_output=True, text=True, timeout=120)

    def test_establishment_to_loop(self):
        # 1. Establishment: init_db tạo schema (dataset_mode=empty)
        r = self._run(INIT_DB)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        conn = sqlite3.connect(self.db)
        mode = conn.execute(
            "SELECT value FROM meta WHERE key='dataset_mode'").fetchone()[0]
        self.assertEqual(mode, "empty")

        # 2. Seed dữ liệu thật (hôm nay -> fresh)
        today = date.today().isoformat()
        conn.execute(
            "INSERT INTO dim_features (feature_id, feature_name, category, zone, status, created_at) "
            "VALUES ('core_funnel', 'Core Funnel', 'core', 'foundation', 'active', ?)", (today,))
        conn.execute(
            "INSERT INTO fact_funnel_daily (date, feature_id, step_1_visits, step_2_engagements, "
            "step_3_conversions, step_4_value_events, revenue_vnd) VALUES (?, 'core_funnel', 1000, 400, 40.5, 30, 5000000)",
            (today,))
        conn.execute(
            "INSERT INTO fact_search_daily (date, keyword, clicks, impressions, ctr, position, page) "
            "VALUES (?, 'giay chay bo', 120, 1000, 12.0, 1.8, 'https://integ.local/giay-chay-bo')",
            (today,))
        conn.execute(
            "INSERT INTO fact_ads_daily (date, source, campaign_name, adset_name, spend, clicks, conversions) "
            "VALUES (?, 'google_ads', 'Search - Giay Chay Bo', 'Exact', 500000, 200, 5.5)",
            (today,))
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('dataset_mode', 'real')")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('last_ingest_at', ?)",
            (__import__("datetime").datetime.now().isoformat(timespec="seconds"),))
        conn.commit()

        # 3. Data contract phải pass (gồm check conversions REAL)
        r = self._run(KERNEL_SCRIPTS / "check_data_contract.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        # 4. Lifecycle phải là ACTIVE
        r = self._run(KERNEL_SCRIPTS / "check_project_state.py", "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lc = json.loads(r.stdout)
        self.assertEqual(lc["state"], "ACTIVE", lc)

        # 5. Scan & Action: paid-organic overlap phát hiện keyword
        conn.row_factory = sqlite3.Row
        ov = ads_seo.analyze_paid_organic_overlap(conn, days=28)
        conn.close()
        self.assertEqual(ov["overlap_count"], 1)
        self.assertEqual(ov["overlaps"][0]["keyword"], "giay chay bo")

        # 6. Dashboard render được từ data vừa nạp
        from dashboard_data import collect
        from dashboard_render import build
        html = build({}, collect({}, self.db))
        self.assertIn("dashboard", html.lower())
        self.assertGreater(len(html), 5000)

        # 7. Loop chạy được (--audit không cần credentials)
        r = self._run(KERNEL_SCRIPTS / "loop.py", "--audit")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
