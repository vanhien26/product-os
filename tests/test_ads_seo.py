"""Unit tests cho Ads Landing Page Guard và Paid vs Organic Overlap."""

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "src" / "product_os" / "kernel" / "scripts"))

import scan_web  # noqa: E402
from product_os import ads_seo, gsc_growth, mcp_server  # noqa: E402
from product_os.init_workspace import scaffold_workspace  # noqa: E402


class TestAdsSeoGuardAndOverlap(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pos_ads_seo_"))
        self.ws = self.tmp / ".product-os"
        scaffold_workspace(self.ws, copy=True)
        (self.ws / "config.yaml").write_text(
            "project:\n  name: AdsSeoTest\n  domain: example.com\n"
            "data_sources:\n  meta_ads:\n    enabled: true\n    access_mode: read_write_paused\n",
            encoding="utf-8",
        )
        db = self.ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
        schema_sql = (self.ws / "07_ANALYTICS" / "schema.sql").read_text(encoding="utf-8")
        conn = sqlite3.connect(db)
        conn.executescript(schema_sql)
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('dataset_mode', 'real')")
        conn.execute(
            "INSERT INTO fact_search_daily VALUES ('2026-12-01', 'giay chay bo', 120, 1000, 12.0, 1.8, 'https://example.com/giay-chay-bo')"
        )
        conn.execute(
            "INSERT INTO fact_ads_daily (date, source, account_id, campaign_id, campaign_name, adset_id, adset_name, spend, currency, impressions, clicks, reach, conversions, reported_revenue) "
            "VALUES ('2026-12-01', 'google_ads', 'acc_1', 'camp_1', 'Search - Giay Chay Bo', 'adset_1', 'Exact Giay Chay Bo', 500000, 'VND', 10000, 200, 8000, 5, 1000000)"
        )
        conn.commit()
        conn.close()

        self.old_env = os.environ.get("PRODUCT_OS_ROOT")
        os.environ["PRODUCT_OS_ROOT"] = str(self.ws)

    def tearDown(self):
        if self.old_env is None:
            os.environ.pop("PRODUCT_OS_ROOT", None)
        else:
            os.environ["PRODUCT_OS_ROOT"] = self.old_env
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_landing_page_guard_blocks_unhealthy_url_and_allows_healthy(self):
        now_iso = datetime.now(timezone.utc).isoformat()
        (self.ws / "reports" / "web_scan.json").write_text(
            json.dumps({
                "scanned_at": now_iso,
                "pages": [
                    {"url": "https://example.com/giay-chay-bo", "status": 200},
                    {"url": "https://example.com/broken-lp", "status": 500},
                ],
                "issues": [
                    {
                        "code": "http_error",
                        "url": "https://example.com/broken-lp",
                        "severity": "critical",
                        "message": "HTTP 500",
                    }
                ]
            }),
            encoding="utf-8",
        )
        (self.ws / "reports" / "cwv.json").write_text(
            json.dumps({
                "generated_at": now_iso,
                "results": [
                    {
                        "ok": True,
                        "url": "https://example.com/giay-chay-bo",
                        "lab": {"lcp": {"verdict": "good"}},
                    },
                    {
                        "ok": True,
                        "url": "https://example.com/slow-lp",
                        "lab": {"lcp": {"verdict": "poor"}},
                    }
                ]
            }),
            encoding="utf-8",
        )

        blocked_scan = mcp_server.check_ads_action_guard(
            action="create_campaign",
            target_id="camp_x",
            target_status="PAUSED",
            approved_by_user=True,
            landing_url="https://example.com/broken-lp",
        )
        self.assertFalse(blocked_scan["allowed"])
        self.assertIn("LANDING_PAGE_UNHEALTHY", blocked_scan["reason"])

        blocked_cwv = mcp_server.check_ads_action_guard(
            action="update_budget",
            target_id="camp_y",
            budget_change_pct=10.0,
            approved_by_user=True,
            landing_url="https://example.com/slow-lp",
        )
        self.assertFalse(blocked_cwv["allowed"])
        self.assertIn("CWV_POOR:LCP", blocked_cwv["reason"])

        allowed = mcp_server.check_ads_action_guard(
            action="create_campaign",
            target_id="camp_ok",
            target_status="PAUSED",
            approved_by_user=True,
            landing_url="https://example.com/giay-chay-bo",
        )
        self.assertTrue(allowed["allowed"])

    def test_landing_page_guard_unknown_blocks_without_data(self):
        # Không có report nào -> UNKNOWN -> block (fail-closed)
        blocked = mcp_server.check_ads_action_guard(
            action="create_campaign",
            target_id="camp_x",
            target_status="PAUSED",
            approved_by_user=True,
            landing_url="https://example.com/bat-ky",
        )
        self.assertFalse(blocked["allowed"])
        self.assertIn("LANDING_PAGE_UNKNOWN", blocked["reason"])

        # Report cũ (stale) -> vẫn UNKNOWN, không được coi là healthy
        stale = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        (self.ws / "reports").mkdir(parents=True, exist_ok=True)
        (self.ws / "reports" / "web_scan.json").write_text(
            json.dumps({"scanned_at": stale, "pages": [], "issues": []}),
            encoding="utf-8",
        )
        lp = ads_seo.inspect_landing_page(self.ws, "https://example.com/bat-ky")
        self.assertEqual(lp["status"], "UNKNOWN")
        self.assertFalse(lp["healthy"])

    def test_landing_page_guard_unverified_lp_opt_in(self):
        # Opt-in allow_unverified_lp: UNKNOWN vẫn qua được NHƯNG phải approved + PAUSED,
        # và reason phải kèm cảnh báo LP_UNVERIFIED.
        bench = self.ws / "packs" / "meta-ads" / "benchmarks.yaml"
        t = bench.read_text(encoding="utf-8")
        bench.write_text(t.replace("allow_unverified_lp: false",
                                    "allow_unverified_lp: true"), encoding="utf-8")

        res = mcp_server.check_ads_action_guard(
            action="create_campaign",
            target_id="camp_q",
            target_status="PAUSED",
            approved_by_user=True,
            landing_url="https://example.com/chua-kiem-tra",
        )
        self.assertTrue(res["allowed"])
        self.assertIn("LP_UNVERIFIED", res["reason"])

        # Vẫn chặn khi thiếu approved_by_user
        res2 = mcp_server.check_ads_action_guard(
            action="create_campaign",
            target_id="camp_q2",
            target_status="PAUSED",
            approved_by_user=False,
            landing_url="https://example.com/chua-kiem-tra",
        )
        self.assertFalse(res2["allowed"])

    def test_paid_organic_overlap_detects_top_rank_cannibalization(self):
        res = mcp_server.analyze_paid_organic_overlap(top_rank_threshold=3.0)
        self.assertEqual(res["overlap_count"], 1)
        ov = res["overlaps"][0]
        self.assertEqual(ov["keyword"], "giay chay bo")
        self.assertEqual(ov["ad_spend"], 500000.0)
        self.assertIn(ov["match_type"], ("phrase", "token_overlap", "exact"))
        self.assertIn(ov["confidence"], ("high", "medium", "low"))

    def test_overlap_window_excludes_stale_rows(self):
        # Keyword + campaign CHỈ tồn tại trong dữ liệu cũ ngoài window -> không overlap
        conn = sqlite3.connect(self.ws / "07_ANALYTICS" / "data" / "analytics.sqlite")
        conn.execute(
            "INSERT INTO fact_search_daily VALUES ('2020-01-01', 'tu khoa cu xyz', 50, 500, 1.0, 5.0, 'https://example.com/old')"
        )
        conn.execute(
            "INSERT INTO fact_ads_daily (date, source, campaign_name, adset_name, spend) "
            "VALUES ('2020-01-01', 'google_ads', 'Tu Khoa Cu XYZ', '', 999)"
        )
        conn.commit()
        # MAX(date) vẫn là 2026-12-01 -> window 28 ngày loại data 2020
        res = ads_seo.analyze_paid_organic_overlap(conn, days=28)
        conn.close()
        keywords = {o["keyword"] for o in res["overlaps"]}
        self.assertNotIn("tu khoa cu xyz", keywords)
        # dữ liệu mới vẫn overlap bình thường
        self.assertEqual(res["overlap_count"], 1)

    def test_schema_eeat_completeness_and_search_updates_filter(self):
        html = """<!doctype html><html lang="vi"><head>
        <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Test Article</title><meta name="description" content="Desc">
        <link rel="canonical" href="https://example.com/a"><link rel="icon" href="/favicon.ico">
        <script type="application/ld+json">{"@type":"Article","headline":"Hi"}</script>
        <script type="application/ld+json">{"@type":"Product","name":"Shoe"}</script>
        </head><body><h1>Test</h1><p>Word content enough.</p></body></html>"""
        findings, _, _, record = scan_web.audit_page(
            "https://example.com/a", 200, {"content-type": "text/html"}, html.encode("utf-8")
        )
        codes = {f["code"] for f in findings}
        self.assertIn("incomplete_schema_article", codes)
        self.assertIn("incomplete_schema_product", codes)
        self.assertEqual(record["schema_types"], ["Article", "Product"])

        now = datetime(2026, 12, 2, tzinfo=timezone.utc)
        incidents = [
            {"id": "1", "service_name": "Ranking", "external_desc": "Dec Core Update", "begin": "2026-11-20T00:00:00Z", "end": None},
            {"id": "2", "service_name": "Ranking", "external_desc": "Old Update", "begin": "2026-06-01T00:00:00Z", "end": "2026-06-15T00:00:00Z"},
        ]
        recent = ads_seo.filter_recent_search_updates(incidents, days=30, now=now)
        self.assertEqual(len(recent), 1)
        self.assertEqual(recent[0]["id"], "1")
        self.assertTrue(recent[0]["ongoing"])

    def test_gsc_growth_uses_max_date_and_soft_matching(self):
        schema_sql = (self.ws / "07_ANALYTICS" / "schema.sql").read_text(encoding="utf-8")
        conn = sqlite3.connect(":memory:")
        conn.executescript(schema_sql)
        conn.execute(
            "INSERT INTO fact_search_daily VALUES ('2025-01-15', 'giay chay bo nam', 10, 500, 2.0, 7.5, 'https://example.com/a')"
        )
        conn.execute(
            "INSERT INTO fact_search_daily VALUES ('2025-01-15', 'giay chay bo nam', 5, 300, 1.6, 9.0, 'https://example.com/b')"
        )
        cannibal = gsc_growth.find_seo_cannibalization(conn, days=28)
        self.assertEqual(cannibal["keywords_found"], 1)
        brief = gsc_growth.generate_content_brief(conn, topic="cach chon giay chay bo cho nguoi moi", days=28)
        conn.close()
        self.assertGreaterEqual(brief["data_sources"]["keywords_matched"], 1)
        sections = [s["section"] for s in brief["outline"]["sections"]]
        self.assertIn("Kết luận + CTA chuyển đổi chính", sections)


if __name__ == "__main__":
    unittest.main()
