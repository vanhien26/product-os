"""Unit tests cho Hybrid Memory (SQLite FTS5 + Temporal Graph) và MCP tools."""

import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from product_os import mcp_server, memory  # noqa: E402
from agent_helpers import call_gated_write as _call_gated  # noqa: E402


class TestHybridMemory(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pos_mem_"))
        self.ws = self.tmp / "ws"
        (self.ws / "07_ANALYTICS" / "data").mkdir(parents=True)
        self.db = self.ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
        schema_sql = (
            REPO_ROOT / "src" / "product_os" / "kernel" / "07_ANALYTICS" / "schema.sql"
        ).read_text(encoding="utf-8")
        conn = sqlite3.connect(self.db)
        conn.executescript(schema_sql)
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('dataset_mode', 'real')")
        conn.close()
        (self.ws / "config.yaml").write_text(
            "project:\n  name: MemTest\n  domain: mem.local\n",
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

    def test_insight_decision_graph_and_supersedes(self):
        ins = _call_gated(mcp_server.log_insight,
            pain_point="Khách hàng bỏ giỏ hàng vì phí ship hiện ở bước cuối",
            source="interview",
            segment="new_buyer",
            feature_key="checkout",
            evidence_quote="Tới bước thanh toán mới thấy phí ship cao nên thoát luôn",
            severity=5,
        )
        self.assertEqual(ins["feature_key"], "checkout")

        d1 = _call_gated(mcp_server.log_decision,
            decision_name="Hiển thị ước tính phí ship ngay tại trang giỏ hàng",
            metric_name="checkout_cvr",
            baseline_val=2.0,
            target_val=3.0,
            review_date="2026-12-20",
            feature_key="checkout",
            insight_ids=[ins["id"]],
        )
        self.assertEqual(d1["status"], "IN_PROGRESS")

        res = mcp_server.recall_memory(query="phí ship", feature_key="checkout")
        seed_ids = {s["node_id"] for s in res["seeds"]}
        rel_triples = {(r["src_node"], r["relation"], r["dst_node"]) for r in res["relations"]}
        self.assertIn(f"insight:{ins['id']}", seed_ids)
        self.assertIn((f"decision:{d1['id']}", "ADDRESSES", f"insight:{ins['id']}"), rel_triples)
        self.assertIn((f"insight:{ins['id']}", "AFFECTS", "feature:checkout"), rel_triples)

        d2 = _call_gated(mcp_server.log_decision,
            decision_name="Miễn phí ship cho đơn từ 300k thay vì chỉ báo giá sớm",
            metric_name="checkout_cvr",
            baseline_val=2.2,
            target_val=3.5,
            review_date="2027-01-15",
            feature_key="checkout",
            insight_ids=[ins["id"]],
            supersedes_decision_id=d1["id"],
        )

        active_only = mcp_server.recall_memory(
            query="phí ship", feature_key="checkout", include_superseded=False
        )
        all_nodes = {n["node_id"] for n in active_only["seeds"] + active_only["neighbors"]}
        self.assertIn(f"decision:{d2['id']}", all_nodes)
        self.assertNotIn(f"decision:{d1['id']}", all_nodes)

        with_old = mcp_server.recall_memory(
            query="phí ship", feature_key="checkout", include_superseded=True
        )
        all_with_old = {n["node_id"] for n in with_old["seeds"] + with_old["neighbors"]}
        self.assertIn(f"decision:{d1['id']}", all_with_old)

    def test_update_decision_status_and_readonly_empty_db(self):
        conn = sqlite3.connect(self.db)
        conn.execute("DROP TABLE memory_nodes")
        conn.commit()
        conn.close()

        ro_conn = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        empty_res = memory.recall_memory(ro_conn, query="checkout")
        ro_conn.close()
        self.assertEqual(empty_res["seeds"], [])
        self.assertIn("message", empty_res)

        d1 = _call_gated(mcp_server.log_decision,
            decision_name="Rút gọn form đăng ký còn 2 trường",
            metric_name="signup_cvr",
            baseline_val=10.0,
            target_val=15.0,
            review_date="2026-12-30",
            feature_key="onboarding",
        )
        wconn = sqlite3.connect(self.db)
        memory.update_decision_status(wconn, d1["id"], "ACHIEVED", actual_val=16.2)
        row = wconn.execute(
            "SELECT status, summary FROM memory_nodes WHERE node_id = ?",
            (f"decision:{d1['id']}",),
        ).fetchone()
        wconn.close()
        self.assertEqual(row[0], "ACHIEVED")
        self.assertIn("16.2", row[1])


if __name__ == "__main__":
    unittest.main()
