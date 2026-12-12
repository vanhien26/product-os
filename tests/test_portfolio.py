"""Tests cho portfolio nhiều dự án (Phase 3, mức một Marketer nhiều workspace)."""

import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from product_os.portfolio import list_projects  # noqa: E402


def _workspace(root: Path, name: str, *, template: bool, owner: str = "") -> Path:
    ws = root / name
    (ws / "07_ANALYTICS" / "data").mkdir(parents=True)
    proj_name = "{{PROJECT_NAME}}" if template else f"Dự án {name}"
    (ws / "config.yaml").write_text(
        "project:\n"
        f"  name: \"{proj_name}\"\n"
        f"  owner: \"{owner or ('{{PROJECT_OWNER}}' if template else 'Lan Anh')}\"\n"
        "  version: \"1.0.0\"\n"
        "  domain: \"example.vn\"\n",
        encoding="utf-8",
    )
    db = ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    recent = (date.today() - timedelta(days=1)).isoformat() + "T00:00:00+00:00"
    conn.execute("INSERT INTO meta VALUES ('dataset_mode', 'real')")
    conn.execute("INSERT INTO meta VALUES ('last_ingest_at', ?)", (recent,))
    conn.execute(
        "CREATE TABLE decision_audit_trail (id INTEGER PRIMARY KEY, decision_name TEXT, "
        "status TEXT, review_date TEXT)"
    )
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    conn.execute("INSERT INTO decision_audit_trail VALUES (1, 'Việc A', 'IN_PROGRESS', ?)", (yesterday,))
    conn.execute("INSERT INTO decision_audit_trail VALUES (2, 'Việc B', 'IN_PROGRESS', '2999-01-01')")
    conn.commit()
    conn.close()
    return ws


class TestPortfolio(unittest.TestCase):
    def test_lists_child_workspaces_with_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _workspace(root, "shop-a", template=False)
            _workspace(root, "shop-b", template=True)
            (root / "khong-phai-du-an").mkdir()
            result = list_projects(str(root))
            self.assertEqual(result["count"], 2)
            by_name = {p["path"].split("/")[-1]: p for p in result["projects"]}
            self.assertEqual(by_name["shop-a"]["dataset"]["mode"], "real")
            self.assertEqual(by_name["shop-a"]["decisions"]["in_progress"], 2)
            self.assertEqual(by_name["shop-a"]["decisions"]["overdue"], 1)
            self.assertFalse(by_name["shop-a"]["is_template"])
            self.assertTrue(by_name["shop-b"]["is_template"])
            self.assertIsNone(by_name["shop-a"]["knowledge_base"])

    def test_root_itself_can_be_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Dựng workspace ngay tại root
            (root / "07_ANALYTICS" / "data").mkdir(parents=True)
            (root / "config.yaml").write_text(
                'project:\n  name: "Root Project"\n  owner: "Lan Anh"\n', encoding="utf-8"
            )
            result = list_projects(str(root))
            self.assertEqual(result["count"], 1)
            self.assertEqual(result["projects"][0]["name"], "Root Project")

    def test_knowledge_summary_counts_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ws = _workspace(root, "shop-a", template=False)
            (ws / "00_HARNESS_CORE").mkdir(parents=True)
            payload = {
                "reference_date": "2026-12-12",
                "sources": [
                    {"id": "a", "status": "fresh"},
                    {"id": "b", "status": "stale"},
                    {"id": "c", "status": "normative"},
                ],
            }
            (ws / "00_HARNESS_CORE" / "knowledge_freshness.json").write_text(
                json.dumps(payload), encoding="utf-8"
            )
            result = list_projects(str(root))
            kb = result["projects"][0]["knowledge_base"]
            self.assertEqual(kb["total"], 3)
            self.assertEqual(kb["stale"], 1)

    def test_empty_dir_returns_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = list_projects(tmp)
            self.assertEqual(result["count"], 0)
            self.assertEqual(result["projects"], [])


if __name__ == "__main__":
    unittest.main()
