"""Unit tests cho Product OS core: probe_host_repo, seed_dim_features và mcp_server."""

import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "src/product_os/kernel/scripts"))
sys.path.insert(0, str(REPO_ROOT / "src/product_os/kernel/scripts" / "lib"))
sys.path.insert(0, str(REPO_ROOT / "src/product_os/kernel/packs" / "meta-ads"))
sys.path.insert(0, str(REPO_ROOT / "src/product_os/kernel/packs" / "google-ads"))
sys.path.insert(0, str(REPO_ROOT / "src/product_os/kernel/packs" / "backend-mcp"))

import check_secrets_leak  # noqa: E402
import init_project  # noqa: E402
import ingest_commerce_csv  # noqa: E402
import ingest_meta_ads_csv  # noqa: E402
import ingest_google_ads_csv  # noqa: E402
import loop as loop_mod  # noqa: E402
import probe_host_repo  # noqa: E402
import scan_web  # noqa: E402
import secrets_vault  # noqa: E402

try:
    from product_os import mcp_server  # noqa: E402
except SystemExit:
    import types

    fastmcp_mod = types.ModuleType("mcp.server.fastmcp")

    class _StubFastMCP:
        def __init__(self, *args, **kwargs):
            pass

        def tool(self):
            return lambda fn: fn

        def run(self, *args, **kwargs):
            pass

    fastmcp_mod.FastMCP = _StubFastMCP
    mcp_mod = types.ModuleType("mcp")
    server_mod = types.ModuleType("mcp.server")
    sys.modules["mcp"] = mcp_mod
    sys.modules["mcp.server"] = server_mod
    sys.modules["mcp.server.fastmcp"] = fastmcp_mod
    from product_os import mcp_server  # noqa: E402

from agent_helpers import call_gated_write as _call_gated  # noqa: E402


class TestScanDiff(unittest.TestCase):
    def test_cross_site_diff_is_ignored(self):
        prev = {"website_url": "https://a.example", "issues": [{"code": "x", "url": "https://a.example"}]}
        curr = {"website_url": "https://b.example", "issues": []}
        self.assertIsNone(scan_web.diff_scans(prev, curr))

    def test_missing_website_url_is_not_compared(self):
        prev = {"issues": []}
        curr = {"website_url": "https://a.example", "issues": []}
        self.assertIsNone(scan_web.diff_scans(prev, curr))

    def test_same_site_diff_reports_new_and_resolved(self):
        prev = {"website_url": "https://a.example", "issues": [{"code": "old", "url": "https://a.example"}]}
        curr = {"website_url": "https://a.example", "issues": [{"code": "new", "url": "https://a.example"}]}
        diff = scan_web.diff_scans(prev, curr)
        self.assertEqual([i["code"] for i in diff["new_issues"]], ["new"])
        self.assertEqual([i["code"] for i in diff["resolved_issues"]], ["old"])


class TestProbeHostRepo(unittest.TestCase):
    def test_detects_nextjs_and_ga4(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(
                '{"dependencies": {"next": "15.0.0", "react": "19.0.0"}}',
                encoding="utf-8",
            )
            (root / "app").mkdir()
            (root / "app" / "layout.tsx").write_text(
                "gtag('config', 'G-ABC1234567');",
                encoding="utf-8",
            )
            res = probe_host_repo.probe_repo(root)
            self.assertEqual(res["stack"]["project_kind"], "web_app")
            self.assertIn("Next.js", res["stack"]["frameworks"])
            self.assertIn("ga4", res["analytics"]["sdks"])
            self.assertEqual(res["recommendation"]["recommended_pack"], "packs/web-analytics")
            self.assertFalse(res["graphify"]["has_graph"])

            res_capped = probe_host_repo.probe_repo(root, max_files=1)
            self.assertTrue(res_capped["graphify"]["needs_deep_code_map"])

    def test_detects_python_backend_and_posthog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pyproject.toml").write_text(
                '[project]\ndependencies = ["fastapi", "posthog"]',
                encoding="utf-8",
            )
            res = probe_host_repo.probe_repo(root)
            self.assertEqual(res["stack"]["project_kind"], "backend_api")
            self.assertIn("FastAPI", res["stack"]["frameworks"])
            self.assertEqual(res["recommendation"]["recommended_pack"], "_template_pack")


class TestInitProjectSeed(unittest.TestCase):
    def test_seed_dim_features_default_and_custom(self):
        schema_sql = (REPO_ROOT / "src/product_os/kernel/""07_ANALYTICS" / "schema.sql").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "analytics.sqlite"
            conn = sqlite3.connect(db)
            conn.executescript(schema_sql)
            conn.close()

            n1 = init_project.seed_dim_features(db, [], "DemoWeb")
            self.assertEqual(n1, 1)
            n2 = init_project.seed_dim_features(db, [
                {"name": "Checkout Flow", "category": "checkout", "zone": "foundation"},
                {"name": "Pricing Page", "category": "core", "zone": "harvest"},
            ], "DemoWeb")
            self.assertEqual(n2, 2)

            conn = sqlite3.connect(db)
            rows = conn.execute(
                "SELECT feature_id, category, zone FROM dim_features ORDER BY feature_id"
            ).fetchall()
            conn.close()
            self.assertEqual(
                rows,
                [("checkout_flow", "checkout", "foundation"),
                 ("core_funnel", "core", "foundation"),
                 ("pricing_page", "core", "harvest")])


class TestMcpServer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.ws = Path(self.tmp)
        (self.ws / "07_ANALYTICS" / "data").mkdir(parents=True)
        db = self.ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
        conn = sqlite3.connect(db)
        conn.executescript((REPO_ROOT / "src/product_os/kernel/""07_ANALYTICS" / "schema.sql").read_text(encoding="utf-8"))
        conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('dataset_mode', 'real')")
        conn.commit()
        conn.close()

        (self.ws / "config.yaml").write_text(
            "project:\n"
            "  name: TestProj\n"
            "  domain: test.local\n"
            "data_sources:\n"
            "  ga4:\n    enabled: true\n"
            "  gsc:\n    enabled: true\n"
            "  gtm:\n    enabled: false\n"
            "  bing_webmaster:\n    enabled: true\n"
            "  clarity:\n    enabled: true\n"
            "  mcp:\n    enabled: false\n",
            encoding="utf-8",
        )
        self.old_env = os.environ.get("PRODUCT_OS_ROOT")
        os.environ["PRODUCT_OS_ROOT"] = str(self.ws)

    def tearDown(self):
        if self.old_env is None:
            os.environ.pop("PRODUCT_OS_ROOT", None)
        else:
            os.environ["PRODUCT_OS_ROOT"] = self.old_env
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_profile_and_decisions(self):
        profile = mcp_server.get_project_profile()
        self.assertIn("bing_webmaster", profile["data_sources"])
        self.assertIn("clarity", profile["data_sources"])
        self.assertTrue(profile["data_sources"]["clarity"]["enabled"])

        status = mcp_server.product_os_status()
        self.assertEqual(status["project"], "TestProj")
        self.assertEqual(status["dataset_mode"], "real")

        created = _call_gated(mcp_server.log_decision,
            decision_name="Add pricing FAQ",
            metric_name="cvr",
            baseline_val=1.5,
            target_val=2.5,
            review_date="2026-12-31",
        )
        self.assertIn("id", created)
        decisions = mcp_server.list_decisions("IN_PROGRESS")
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["decision_name"], "Add pricing FAQ")

    def test_meta_ads_ingest_and_blended_roas(self):
        csv_path = self.ws / "meta.csv"
        csv_path.write_text(
            "Day,Campaign name,Ad set name,Amount spent (VND),Impressions,Link clicks,Purchases,Purchases conversion value\n"
            "2026-11-28,Campaign_A,Adset_1,1000000,50000,800,10,5000000\n",
            encoding="utf-8",
        )
        rows = ingest_meta_ads_csv.parse_csv_rows(csv_path, account_id="act_999")
        self.assertEqual(len(rows), 1)
        db = self.ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
        conn = sqlite3.connect(db)
        conn.execute(
            "INSERT INTO dim_features VALUES ('core_funnel','Core','core','foundation','active','2026-11-28')"
        )
        conn.execute(
            "INSERT INTO fact_commerce_daily VALUES ('2026-11-28','core_funnel',4,3000000,'VND','woocommerce',4)"
        )
        ingest_meta_ads_csv.upsert_ads_rows(conn, rows)
        conn.commit()
        conn.close()

        ads = mcp_server.query_ads()
        self.assertEqual(len(ads["campaigns"]), 1)
        self.assertEqual(ads["campaigns"][0]["platform_roas"], 5.0)
        self.assertEqual(ads["blended_daily"][0]["blended_roas"], 3.0)

    def test_google_ads_csv_ingest(self):
        csv_path = self.ws / "gads.csv"
        csv_path.write_text(
            "Day,Campaign,Campaign ID,Ad group,Ad group ID,Impr.,Clicks,Cost,Conversions,Conv. value\n"
            "2026-11-28,Brand Search,111,SG Brand,9001,1200,340,\"1.234.567\",\"12\",\"4.500.000\"\n",
            encoding="utf-8",
        )
        rows = ingest_google_ads_csv.parse_csv_rows(csv_path, account_id="123-456-7890")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["source"], "google_ads")
        self.assertEqual(rows[0]["spend"], 1234567.0)
        self.assertEqual(rows[0]["reported_revenue"], 4500000.0)
        self.assertEqual(rows[0]["adset_name"], "SG Brand")

        db = self.ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
        conn = sqlite3.connect(db)
        ingest_google_ads_csv.upsert_ads_rows(conn, rows)
        conn.commit()
        conn.close()
        ads = mcp_server.query_ads()
        self.assertEqual(ads["campaigns"][0]["source"], "google_ads")
        self.assertEqual(ads["campaigns"][0]["spend"], 1234567.0)

    def test_commerce_csv_ingest_groups_and_seeds_feature(self):
        orders_csv = self.ws / "orders.csv"
        orders_csv.write_text(
            "created_at,total_price,currency\n"
            "2026-11-28T10:00:00,1500000,VND\n"
            "2026-11-28T14:30:00,2500000,VND\n",
            encoding="utf-8",
        )
        rows = ingest_commerce_csv.aggregate_commerce_csv(orders_csv, source="woocommerce")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["orders"], 2)
        self.assertEqual(rows[0]["revenue"], 4000000.0)

        db = self.ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
        conn = sqlite3.connect(db)
        inserted = ingest_commerce_csv.upsert_commerce_rows(conn, rows)
        conn.commit()
        conn.close()
        self.assertEqual(inserted, 1)
        commerce = mcp_server.query_commerce()
        self.assertEqual(commerce[0]["revenue"], 4000000.0)

    def test_mcp_ads_guard_blocks_unsafe_and_allows_approved(self):
        # 1. Mặc định không có meta_ads -> read_only -> chặn update_budget
        blocked_ro = mcp_server.check_ads_action_guard(
            action="update_budget", target_id="adset_1", budget_change_pct=10.0, approved_by_user=True
        )
        self.assertFalse(blocked_ro["allowed"])

        # Bật read_write_paused trong config + tạo thư mục scripts/lib cho workspace tạm
        (self.ws / "scripts" / "lib").mkdir(parents=True)
        shutil.copy2(REPO_ROOT / "src/product_os/kernel/scripts" / "lib" / "mcp_guard.py", self.ws / "scripts" / "lib" / "mcp_guard.py")
        (self.ws / "packs" / "meta-ads").mkdir(parents=True)
        shutil.copy2(REPO_ROOT / "src/product_os/kernel/packs" / "meta-ads" / "benchmarks.yaml", self.ws / "packs" / "meta-ads" / "benchmarks.yaml")
        (self.ws / "config.yaml").write_text(
            "project:\n  name: TestProj\n  domain: test.local\n"
            "data_sources:\n  meta_ads:\n    enabled: true\n    access_mode: read_write_paused\n",
            encoding="utf-8",
        )

        # 2. Tạo campaign ACTIVE -> bị chặn
        blocked_active = mcp_server.check_ads_action_guard(
            action="create_campaign", target_status="ACTIVE", approved_by_user=True
        )
        self.assertFalse(blocked_active["allowed"])

        # 3. Tăng budget 35% (>20%) -> bị chặn
        blocked_pct = mcp_server.check_ads_action_guard(
            action="update_budget", target_id="adset_1", budget_change_pct=35.0, approved_by_user=True
        )
        self.assertFalse(blocked_pct["allowed"])

        # 4. Tăng budget 15% nhưng chưa duyệt -> bị chặn
        blocked_no_approve = mcp_server.check_ads_action_guard(
            action="update_budget", target_id="adset_1", budget_change_pct=15.0, approved_by_user=False
        )
        self.assertFalse(blocked_no_approve["allowed"])

        # 5. Đủ điều kiện an toàn -> được phép & ghi audit log + kích hoạt cooldown cho lần gọi kế tiếp
        ok = mcp_server.check_ads_action_guard(
            action="update_budget", target_id="adset_1", budget_change_pct=15.0, approved_by_user=True
        )
        self.assertTrue(ok["allowed"])
        self.assertTrue((self.ws / "07_ANALYTICS" / "data" / "mcp_audit.jsonl").is_file())

        # 6. Sửa lại cùng target_id ngay sau đó -> bị chặn bởi cooldown 48h
        blocked_cooldown = mcp_server.check_ads_action_guard(
            action="update_budget", target_id="adset_1", budget_change_pct=10.0, approved_by_user=True
        )
        self.assertFalse(blocked_cooldown["allowed"])

        # 7. platform='google_ads' đọc config + benchmarks của pack google-ads
        (self.ws / "packs" / "google-ads").mkdir(parents=True)
        shutil.copy2(REPO_ROOT / "src/product_os/kernel/packs" / "google-ads" / "benchmarks.yaml",
                     self.ws / "packs" / "google-ads" / "benchmarks.yaml")
        (self.ws / "config.yaml").write_text(
            "data_sources:\n  google_ads:\n    access_mode: read_only\n",
            encoding="utf-8",
        )
        blocked_gads = mcp_server.check_ads_action_guard(
            action="update_budget", target_id="ag_1", budget_change_pct=10.0,
            approved_by_user=True, platform="google_ads",
        )
        self.assertFalse(blocked_gads["allowed"])
        self.assertEqual(blocked_gads["platform"], "google_ads")


class TestGscGrowth(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = Path(self.tmp) / "analytics.sqlite"
        conn = sqlite3.connect(self.db)
        conn.executescript(
            (REPO_ROOT / "src/product_os/kernel/" "07_ANALYTICS" / "schema.sql")
            .read_text(encoding="utf-8"))
        conn.executemany(
            "INSERT INTO fact_search_daily (date, keyword, clicks, impressions, ctr, position, page) "
            "VALUES (date('now', ?), ?, ?, ?, ?, ?, ?)",
            [
                # Cannibalization: 1 keyword -> 2 URL cùng nhận traffic
                ("-5 days", "vay tien online", 30, 900, 3.3, 6.0, "https://t.local/vay-online-a"),
                ("-5 days", "vay tien online", 20, 700, 2.9, 7.5, "https://t.local/vay-online-b"),
                # Striking distance: hạng ~10, impressions cao, CTR thấp
                ("-5 days", "the tin dung la gi", 15, 5000, 0.3, 10.0, "https://t.local/the-tin-dung"),
                # Decay: page A tụt clicks kỳ này vs kỳ trước
                ("-40 days", "cach kiem tra cccd", 100, 2000, 5.0, 4.0, "https://t.local/cccd"),
                ("-5 days", "cach kiem tra cccd", 40, 1800, 2.2, 8.0, "https://t.local/cccd"),
                # Keyword informational cho brief
                ("-5 days", "vay tien online la gi", 25, 3000, 0.8, 9.0, "https://t.local/vay-la-gi"),
                ("-5 days", "cach vay tien online nhanh", 10, 1500, 0.7, 12.0, "https://t.local/vay-nhanh"),
            ],
        )
        conn.commit()
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _conn(self):
        conn = sqlite3.connect(self.db)
        conn.row_factory = sqlite3.Row
        return conn

    def test_cannibalization_finds_multi_url_keyword(self):
        from product_os.gsc_growth import find_seo_cannibalization
        res = find_seo_cannibalization(self._conn(), days=28, min_impressions=10)
        kws = {k["keyword"]: k for k in res["keywords"]}
        self.assertIn("vay tien online", kws)
        self.assertEqual(kws["vay tien online"]["url_count"], 2)
        self.assertEqual(len(kws["vay tien online"]["pages"]), 2)

    def test_striking_distance_finds_low_ctr_keyword(self):
        from product_os.gsc_growth import find_striking_distance
        res = find_striking_distance(self._conn(), days=28, min_impressions=100)
        kws = {k["keyword"]: k for k in res["keywords"]}
        self.assertIn("the tin dung la gi", kws)
        self.assertGreater(kws["the tin dung la gi"]["ctr_gap_pct"], 0)
        self.assertGreater(kws["the tin dung la gi"]["potential_clicks_lift"], 0)

    def test_content_decay_detects_click_drop(self):
        from product_os.gsc_growth import find_content_decay
        res = find_content_decay(self._conn(), window_days=28, min_prev_clicks=10)
        pages = {p["page"]: p for p in res["pages"]}
        self.assertIn("https://t.local/cccd", pages)
        self.assertGreater(pages["https://t.local/cccd"]["clicks_drop_pct"], 0)

    def test_content_brief_assembles_outline(self):
        from product_os.gsc_growth import generate_content_brief
        res = generate_content_brief(self._conn(), topic="vay tien online", days=28)
        self.assertEqual(res["topic"], "vay tien online")
        self.assertGreater(res["data_sources"]["keywords_matched"], 0)
        kws = [k["keyword"] for k in res["outline"]["title_suggestions"]]
        self.assertTrue(any("vay" in k for k in kws))
        self.assertIn("sections", res["outline"])
        # Cannibalization warning phải bắt được cụm keyword trùng topic
        self.assertTrue(any("vay tien online" == c["keyword"]
                            for c in res["outline"]["cannibalization_warnings"]))


class TestMemory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = Path(self.tmp) / "analytics.sqlite"
        conn = sqlite3.connect(self.db)
        conn.executescript(
            (REPO_ROOT / "src/product_os/kernel/" "07_ANALYTICS" / "schema.sql")
            .read_text(encoding="utf-8"))
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _conn(self):
        conn = sqlite3.connect(self.db)
        conn.row_factory = sqlite3.Row
        return conn

    def test_fts_matches_vietnamese_without_diacritics(self):
        from product_os import memory
        conn = self._conn()
        memory.log_insight(conn, "Người dùng không hiểu cách đăng ký",
                           source="interview", segment="new_user")
        # Query không dấu phải match insight có dấu
        res = memory.recall_memory(conn, query="cach dang ky", node_types=["insight"])
        self.assertTrue(any("đăng ký" in (s["title"] or "") for s in res["seeds"]))
        conn.close()

    def test_as_of_returns_historical_state(self):
        from product_os import memory
        conn = self._conn()
        memory.sync_decision_node(conn, 1, "Tang gia tri v1", "mau", 100, 200,
                                  status="DONE", logged_at="2026-01-10")
        memory.sync_decision_node(conn, 2, "Tang gia tri v2", "mau", 100, 300,
                                  status="IN_PROGRESS", logged_at="2026-02-01",
                                  supersedes_decision_id=1)
        # Hiện tại: decision 1 đã SUPERSEDED -> bị lọc
        now = memory.recall_memory(conn, node_types=["decision"])
        now_ids = {s["node_id"] for s in now["seeds"]}
        self.assertNotIn("decision:1", now_ids)
        # As-of trước khi bị supersede: decision 1 còn hiệu lực
        past = memory.recall_memory(conn, node_types=["decision"], as_of="2026-01-20")
        past_ids = {s["node_id"] for s in past["seeds"]}
        self.assertIn("decision:1", past_ids)
        conn.close()

    def test_log_insight_dedup_ignores_diacritics_and_source(self):
        from product_os import memory
        conn = self._conn()
        first = memory.log_insight(conn, "Khó khăn khi nạp tiền lần đầu",
                                   source="interview", segment="new_user")
        # Cùng pain_point khác dấu + cùng source/segment -> duplicate
        dup = memory.log_insight(conn, "Kho khan khi nap tien lan dau",
                                 source="interview", segment="new_user")
        self.assertTrue(dup.get("duplicate"))
        self.assertEqual(dup["id"], first["id"])
        # Khác source -> insight mới, không bị chặn
        other = memory.log_insight(conn, "Khó khăn khi nạp tiền lần đầu",
                                   source="survey", segment="new_user")
        self.assertNotEqual(other["id"], first["id"])
        conn.close()


class TestProductIntel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = Path(self.tmp) / "analytics.sqlite"
        conn = sqlite3.connect(self.db)
        conn.executescript(
            (REPO_ROOT / "src/product_os/kernel/" "07_ANALYTICS" / "schema.sql")
            .read_text(encoding="utf-8"))
        conn.execute(
            "INSERT INTO dim_features (feature_id, feature_name, category, zone, "
            "status, created_at) VALUES ('f1', 'Tính năng 1', 'core', 'foundation', "
            "'active', date('now', '-60 days'))")
        # Kỳ này (28 ngày gần nhất): 1000 visits, 40 conv -> CVR 4%
        # Kỳ trước: 500 visits -> delta +100%
        conn.executemany(
            "INSERT INTO fact_funnel_daily (date, feature_id, step_1_visits, "
            "step_2_engagements, step_3_conversions, step_4_value_events, revenue_vnd) "
            "VALUES (date('now', ?), 'f1', ?, ?, ?, ?, ?)",
            [
                ("-5 days", 400, 200, 16, 8, 800.0),
                ("-20 days", 600, 300, 24, 12, 1200.0),
                ("-40 days", 500, 250, 10, 5, 500.0),
            ],
        )
        # Search demand cho PRD brief + recommend
        conn.executemany(
            "INSERT INTO fact_search_daily (date, keyword, clicks, impressions, "
            "ctr, position, page) VALUES (date('now', '-5 days'), ?, ?, ?, ?, ?, ?)",
            [
                ("vay tien online", 30, 900, 3.3, 6.0, "https://t.local/a"),
                ("vay tien online", 20, 700, 2.9, 7.5, "https://t.local/b"),
                ("the tin dung la gi", 15, 5000, 0.3, 10.0, "https://t.local/c"),
            ],
        )
        conn.commit()
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _conn(self):
        conn = sqlite3.connect(self.db)
        conn.row_factory = sqlite3.Row
        return conn

    def test_log_jtbd_creates_node_and_feature_edge(self):
        from product_os import memory
        conn = self._conn()
        res = memory.log_jtbd(
            conn,
            situation="Khách mới cần tiền gấp trong ngày",
            motivation="Chi phí sinh hoạt phát sinh đột xuất",
            outcome="Vay được tiền trong 15 phút",
            feature_key="f1",
            workaround="Vay nóng bên ngoài lãi cao",
        )
        self.assertTrue(res["node_id"].startswith("jtbd:f1:"))
        self.assertFalse(res["updated"])
        # Node jtbd tồn tại và recall được
        rec = memory.recall_memory(conn, node_types=["jtbd"])
        self.assertIn(res["node_id"], {s["node_id"] for s in rec["seeds"]})
        # Edge SERVES -> feature:f1 tồn tại
        edge = conn.execute(
            "SELECT 1 FROM memory_edges WHERE src_node=? AND dst_node='feature:f1'",
            (res["node_id"],)).fetchone()
        self.assertIsNotNone(edge)
        # Ghi lại cùng JTBD -> update, không trùng
        res2 = memory.log_jtbd(
            conn, situation="Khách mới cần tiền gấp trong ngày",
            motivation="Chi phí sinh hoạt phát sinh đột xuất",
            outcome="Vay được tiền trong 15 phút",
            feature_key="f1")
        self.assertTrue(res2["updated"])
        conn.close()

    def test_feature_intelligence_cvr_and_delta(self):
        from product_os.product_intel import feature_intelligence
        res = feature_intelligence(self._conn(), days=28)
        f = next(x for x in res["features"] if x["feature_id"] == "f1")
        self.assertEqual(f["visits"], 1000)
        self.assertEqual(f["conversions"], 40)
        self.assertAlmostEqual(f["cvr_to_conversion_pct"], 4.0)
        # 1000 vs 500 kỳ trước -> +100%
        self.assertAlmostEqual(f["visits_delta_pct"], 100.0)
        conn = self._conn()
        conn.close()

    def test_generate_prd_brief_assembles_evidence(self):
        from product_os import memory
        from product_os.product_intel import generate_prd_brief
        conn = self._conn()
        memory.log_insight(conn, "Khách sợ lãi suất ẩn",
                           source="interview", segment="new_user", feature_key="f1")
        memory.log_jtbd(conn, "Cần tiền gấp", "Trả chi phí đột xuất",
                        "Có tiền trong ngày", feature_key="f1")
        res = generate_prd_brief(conn, problem="vay tien online", feature_key="f1")
        out = res["outline"]
        self.assertEqual(res["problem"], "vay tien online")
        self.assertGreater(res["evidence_counts"]["insights"], 0)
        self.assertGreater(res["evidence_counts"]["jtbds"], 0)
        # Striking distance: keyword hạng 10 impressions cao phải xuất hiện
        sd_kws = [k.get("keyword") for k in out["search_demand"]["striking_distance_opportunities"]]
        self.assertIn("the tin dung la gi", sd_kws)
        # Baseline feature có dữ liệu funnel
        self.assertEqual(out["current_baseline"]["feature_id"], "f1")
        conn.close()

    def test_recommend_initiatives_scores_candidates(self):
        from product_os.product_intel import recommend_initiatives
        res = recommend_initiatives(self._conn(), days=28)
        names = [c["name"] for c in res["candidates"]]
        # Cannibalization: vay tien online có 2 URL
        self.assertTrue(any("cannibalization" in n.lower() for n in names))
        # Feature CVR 4% > ngưỡng 2% nên không có candidate product fix
        self.assertFalse(any("CVR" in n for n in names))
        # RICE scores sorted desc
        scores = [c["rice"] for c in res["candidates"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        conn = self._conn()
        conn.close()


class TestAgentRuntime(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = Path(self.tmp) / "analytics.sqlite"
        conn = sqlite3.connect(self.db)
        conn.executescript(
            (REPO_ROOT / "src/product_os/kernel/" "07_ANALYTICS" / "schema.sql")
            .read_text(encoding="utf-8"))
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_run_lifecycle_and_resume(self):
        from product_os import agent_runtime as ar
        run = ar.start_run(self.db, goal="audit funnel", plan=["query_funnel", "log_decision"])
        rid = run["run_id"]
        ar.log_step(self.db, rid, "query_funnel", (), {"days": 28}, "DONE", 12)
        ar.log_step(self.db, rid, "log_decision", (), {"name": "x"}, "ERROR", 5, "db locked")
        status = ar.get_run(self.db, rid)
        self.assertEqual(status["step_count"], 2)
        self.assertEqual(status["steps"][1]["status"], "ERROR")
        # Resume: biết tool nào xong, tool nào lỗi, plan còn lại
        res = ar.resume_run(self.db, rid)
        self.assertIn("query_funnel", res["completed_tools"])
        self.assertEqual(len(res["failed_steps"]), 1)
        self.assertIn("log_decision", res["pending_plan"])
        ar.finish_run(self.db, rid, status="PAUSED", summary="chờ data")
        self.assertEqual(ar.get_run(self.db, rid)["status"], "PAUSED")

    def test_traced_call_logs_step_and_error(self):
        from product_os import agent_runtime as ar
        rid = ar.start_run(self.db, goal="t")["run_id"]

        def ok_tool(x: int) -> dict:
            return {"result": x}

        def bad_tool() -> dict:
            return {"error": "no data"}

        def crash_tool():
            raise ValueError("boom")

        wrapped_ok = ar.traced_call(self.db, rid, ok_tool)
        wrapped_bad = ar.traced_call(self.db, rid, bad_tool)
        wrapped_crash = ar.traced_call(self.db, rid, crash_tool)

        self.assertEqual(wrapped_ok(5), {"result": 5})
        self.assertEqual(wrapped_bad(), {"error": "no data"})
        with self.assertRaises(ValueError):
            wrapped_crash()

        status = ar.get_run(self.db, rid)
        self.assertEqual([s["status"] for s in status["steps"]],
                         ["DONE", "ERROR", "ERROR"])
        # args_summary không lộ giá trị tham số
        self.assertNotIn("5", status["steps"][0]["args_summary"])

    def test_approval_flow(self):
        from product_os import agent_runtime as ar
        rid = ar.start_run(self.db, goal="t")["run_id"]
        req = ar.request_approval(self.db, rid, "update_budget",
                                  {"campaign": "cmp_1", "pct": 20})
        self.assertEqual(req["status"], "PENDING")
        run = ar.get_run(self.db, rid)
        self.assertEqual(run["approvals"][0]["status"], "PENDING")
        res = ar.resolve_approval(self.db, req["approval_id"], approve=True)
        self.assertEqual(res["status"], "APPROVED")
        # Resolve lần 2 -> NOT_FOUND (đã resolved)
        self.assertEqual(
            ar.resolve_approval(self.db, req["approval_id"], approve=False)["status"],
            "NOT_FOUND")

    def test_tool_tiers_cover_mutating_tools(self):
        from product_os import agent_runtime as ar
        # Tool ghi nội bộ phải có tier write; external guard có tier external
        self.assertEqual(ar.TOOL_TIERS["log_decision"], "write")
        self.assertEqual(ar.TOOL_TIERS["check_ads_action_guard"], "external")
        # Tool đọc mặc định read
        self.assertEqual(ar.TOOL_TIERS.get("query_ads", ar.DEFAULT_TIER), "read")


class TestSecretsVault(unittest.TestCase):
    def test_encrypt_decrypt_mask_and_wrong_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vault_file = root / ".secrets.enc"
            key_file = root / "master.key"
            secret_token = "EAABsbCS1234567890SUPERSECRET"

            secrets_vault.set_secret("META_ACCESS_TOKEN", secret_token, vault_path=vault_file, key_path=key_file)
            self.assertTrue(vault_file.is_file())
            self.assertTrue(key_file.is_file())

            # Đảm bảo không có plaintext trong file mã hóa trên đĩa
            raw_disk = vault_file.read_text(encoding="utf-8")
            self.assertNotIn(secret_token, raw_disk)

            # Giải mã đúng với key hợp lệ
            self.assertEqual(
                secrets_vault.get_secret("META_ACCESS_TOKEN", vault_path=vault_file, key_path=key_file),
                secret_token,
            )

            # list_masked chỉ trả về giá trị đã che
            masked = secrets_vault.list_masked(vault_path=vault_file, key_path=key_file)
            self.assertNotIn(secret_token, masked["META_ACCESS_TOKEN"])
            self.assertIn("***", masked["META_ACCESS_TOKEN"])

            # Sai key -> ném ValueError
            wrong_key = root / "wrong.key"
            wrong_key.write_bytes(b"wrong-master-key-material")
            with self.assertRaises(ValueError):
                secrets_vault.get_secret("META_ACCESS_TOKEN", vault_path=vault_file, key_path=wrong_key)


class TestSecurityAndLoopSignals(unittest.TestCase):
    def test_secret_leak_scanner_detects_plaintext_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "clean.md").write_text("# Clean doc\nNo secrets here.\n", encoding="utf-8")
            self.assertEqual(check_secrets_leak.scan_directory(root), [])

            (root / "config.yaml").write_text("token: EAABsbCS1234567890ABCDEFGHIJKLMN\n", encoding="utf-8")
            findings = check_secrets_leak.scan_directory(root)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0]["type"], "META_ACCESS_TOKEN")

    def test_commerce_csv_filters_cancelled_and_refunded_orders(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "orders.csv"
            csv_path.write_text(
                "created_at,total_price,status,currency\n"
                "2026-11-28,1000000,completed,VND\n"
                "2026-11-28,5000000,cancelled,VND\n"
                "2026-11-28,2000000,refunded,VND\n",
                encoding="utf-8",
            )
            rows = ingest_commerce_csv.aggregate_commerce_csv(csv_path, source="woocommerce")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["orders"], 1)
            self.assertEqual(rows[0]["revenue"], 1000000.0)

    def test_loop_detects_over_attributed_ads(self):
        schema_sql = (REPO_ROOT / "src/product_os/kernel/""07_ANALYTICS" / "schema.sql").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "analytics.sqlite"
            conn = sqlite3.connect(db)
            conn.executescript(schema_sql)
            conn.execute(
                "INSERT INTO dim_features VALUES ('core_funnel','Core','core','foundation','active','2026-11-28')"
            )
            conn.execute(
                "INSERT INTO fact_commerce_daily VALUES ('2026-11-28','core_funnel',2,2000000,'VND','woocommerce',2)"
            )
            conn.execute(
                "INSERT INTO fact_ads_daily VALUES ('2026-11-28','meta_ads','act_1','c1','Camp1','a1','Adset1',1000000,'VND',10000,200,8000,5,5000000)"
            )
            conn.commit()
            signals = loop_mod.evaluate_ads_signals(conn, REPO_ROOT / "src/product_os/kernel/packs" / "meta-ads" / "benchmarks.yaml")
            conn.close()
            self.assertTrue(any("OVER_ATTRIBUTED_ADS" in s for s in signals))


if __name__ == "__main__":
    unittest.main()
