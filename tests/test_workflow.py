import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path


MODULE = Path(__file__).resolve().parents[1] / "src/product_os/kernel/scripts/workflow.py"
spec = importlib.util.spec_from_file_location("workflow_test", MODULE)
workflow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(workflow)


class WorkflowTests(unittest.TestCase):
    def test_queue_deduplicates_per_url_and_keeps_evidence(self):
        scan = {"issues": [
            {"code": "http_error", "url": "https://example.org/a", "severity": "high", "evidence": "HTTP 500"},
            {"code": "http_error", "url": "https://example.org/a", "severity": "high", "evidence": "HTTP 500"},
            {"code": "thin_content", "url": "https://example.org/b", "severity": "medium", "evidence": "Few words"},
        ]}
        items = workflow.queue_from_scan(scan)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["evidence"], "HTTP 500")
        self.assertIsNone(items[0]["owner"])

    def test_enabled_source_without_rows_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config.yaml").write_text("data_sources:\n  ga4:\n    enabled: true\n", encoding="utf-8")
            db = root / "test.sqlite"
            conn = sqlite3.connect(db)
            conn.execute("CREATE TABLE meta (key TEXT, value TEXT)")
            conn.execute("CREATE TABLE fact_funnel_daily (id INTEGER)")
            conn.close()
            states = {x["source"]: x for x in workflow.health(root, db)}
            self.assertEqual(states["ga4"]["state"], "missing")
            self.assertNotEqual(states["ga4"]["state"], "ready")


if __name__ == "__main__":
    unittest.main()
