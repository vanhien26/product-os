"""Tests cho daily ops check (Phase 2) và hàng đợi phê duyệt ngoài MCP."""

import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from product_os import agent_runtime  # noqa: E402
from product_os.daily_check import build_daily_check  # noqa: E402


def _iso(days_ago: int) -> str:
    return (date.today() - timedelta(days=days_ago)).isoformat()


def _make_db(ws: Path) -> Path:
    db = ws / "analytics.sqlite"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("INSERT INTO meta VALUES ('dataset_mode', 'real')")
    conn.execute("INSERT INTO meta VALUES ('last_ingest_at', ?)", (_iso(1) + "T00:00:00+00:00",))
    conn.execute(
        "CREATE TABLE fact_ads_daily (date TEXT, source TEXT, spend REAL, "
        "conversions REAL, impressions INTEGER, clicks INTEGER)"
    )
    # Kỳ này (7 ngày gần nhất): spend 700, conversions 7 -> CPA 100
    conn.execute("INSERT INTO fact_ads_daily VALUES (?, 'meta_ads', 700, 7, 1000, 100)", (_iso(1),))
    # Kỳ trước: spend 350, conversions 7 -> CPA 50. Spend tăng 100%, CPA tăng 100%.
    conn.execute("INSERT INTO fact_ads_daily VALUES (?, 'meta_ads', 350, 7, 900, 90)", (_iso(10),))
    conn.execute(
        "CREATE TABLE fact_search_daily (date TEXT, keyword TEXT, clicks INTEGER, "
        "impressions INTEGER, ctr REAL, position REAL, page TEXT)"
    )
    conn.execute("INSERT INTO fact_search_daily VALUES (?, 'vay nhanh', 10, 500, 2.0, 5.0, '/vay')", (_iso(1),))
    conn.execute("INSERT INTO fact_search_daily VALUES (?, 'vay nhanh', 100, 2000, 5.0, 3.0, '/vay')", (_iso(10),))
    conn.execute(
        "CREATE TABLE decision_audit_trail (id INTEGER PRIMARY KEY, decision_name TEXT, "
        "status TEXT, review_date TEXT)"
    )
    conn.execute(
        "INSERT INTO decision_audit_trail VALUES (1, 'Tang budget Q3', 'IN_PROGRESS', ?)",
        (_iso(2),),
    )
    conn.commit()
    conn.close()
    return db


class TestDailyCheck(unittest.TestCase):
    def test_missing_db_reports_not_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = build_daily_check(Path(tmp) / "nope.sqlite")
            self.assertFalse(result["ok"])
            self.assertTrue(result["signals"])

    def test_ads_and_search_trends(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = _make_db(Path(tmp))
            result = build_daily_check(db, days=7)
            self.assertTrue(result["ok"])
            self.assertEqual(result["dataset"]["mode"], "real")
            ads = {a["source"]: a for a in result["ads"]}
            self.assertAlmostEqual(ads["meta_ads"]["spend_delta_pct"], 100.0)
            self.assertAlmostEqual(ads["meta_ads"]["cpa_delta_pct"], 100.0)
            search = result["search"]
            self.assertEqual(search["clicks"], 10)
            self.assertEqual(search["clicks_prev"], 100)
            self.assertEqual(search["declining_keywords"][0]["keyword"], "vay nhanh")
            self.assertEqual(len(result["overdue_decisions"]), 1)
            joined = " ".join(result["signals"])
            self.assertIn("meta_ads", joined)
            self.assertIn("quá hạn", joined)

    def test_empty_db_without_tables_is_graceful(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "empty.sqlite"
            sqlite3.connect(str(db)).close()
            result = build_daily_check(db)
            self.assertTrue(result["ok"])
            self.assertEqual(result["ads"], [])
            self.assertEqual(result["pending_approvals"], 0)

    def test_pending_approvals_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = _make_db(Path(tmp))
            rid = agent_runtime.ensure_session_run(db)
            agent_runtime.request_approval(db, rid, "log_decision", {"fingerprint": "x"})
            result = build_daily_check(db)
            self.assertEqual(result["pending_approvals"], 1)
            self.assertTrue(any("chờ người duyệt" in s for s in result["signals"]))


class TestListApprovals(unittest.TestCase):
    def test_filter_by_status_and_detail_parsed(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "ledger.sqlite"
            rid = agent_runtime.ensure_session_run(db)
            req = agent_runtime.request_approval(db, rid, "log_decision", {"fingerprint": "abc"})
            agent_runtime.resolve_approval(db, req["approval_id"], approve=True,
                                           resolved_by="hien", note="ok")
            pending = agent_runtime.list_approvals(db, status="PENDING")
            approved = agent_runtime.list_approvals(db, status="APPROVED")
            self.assertEqual(pending, [])
            self.assertEqual(len(approved), 1)
            self.assertEqual(approved[0]["detail"]["fingerprint"], "abc")
            self.assertEqual(approved[0]["resolved_by"], "hien")


if __name__ == "__main__":
    unittest.main()
