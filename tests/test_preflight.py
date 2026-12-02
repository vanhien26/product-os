"""Unit tests cho preflight gates: context, dataset, routing, capability, safety, docs."""

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import llm_client  # noqa: E402
from product_os import preflight  # noqa: E402


def write(path: Path, text: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_db(ws: Path, mode: str, last_ingest_at: str = "") -> None:
    db = ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("INSERT INTO meta VALUES ('dataset_mode', ?)", (mode,))
    if last_ingest_at:
        conn.execute("INSERT INTO meta VALUES ('last_ingest_at', ?)", (last_ingest_at,))
    conn.commit()
    conn.close()


class TestContextGate(unittest.TestCase):
    def test_template_tokens_block_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            write(ws / "config.yaml", "project:\n  name: {{PROJECT_NAME}}\n")
            gate = preflight._check_context(ws, (ws / "config.yaml").read_text())
            self.assertEqual(gate["status"], preflight.WARN)
            self.assertTrue(gate["blocks_analysis"])
            self.assertEqual(gate["details"]["tokens"], ["{{PROJECT_NAME}}"])

    def test_instantiated_config_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            write(ws / "config.yaml", "project:\n  name: demo\n")
            gate = preflight._check_context(ws, (ws / "config.yaml").read_text())
            self.assertEqual(gate["status"], preflight.PASS)
            self.assertFalse(gate["blocks_analysis"])


class TestDatasetGate(unittest.TestCase):
    def test_sample_dataset_blocks_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            make_db(ws, "sample")
            gate = preflight._check_dataset(preflight._dataset_info(ws))
            self.assertEqual(gate["status"], preflight.WARN)
            self.assertTrue(gate["blocks_analysis"])

    def test_real_recent_dataset_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            from datetime import datetime, timezone

            make_db(ws, "real", datetime.now(timezone.utc).isoformat())
            gate = preflight._check_dataset(preflight._dataset_info(ws))
            self.assertEqual(gate["status"], preflight.PASS)

    def test_real_stale_dataset_warns_without_blocking(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            make_db(ws, "real", "2020-01-01T00:00:00+00:00")
            gate = preflight._check_dataset(preflight._dataset_info(ws))
            self.assertEqual(gate["status"], preflight.WARN)
            self.assertFalse(gate["blocks_analysis"])


class TestCapabilityAndSafetyGates(unittest.TestCase):
    def test_unregistered_script_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            write(ws / "scripts" / "a.py", "")
            write(ws / "00_HARNESS_CORE" / "AGENT_CAPABILITIES.yaml", "capabilities: {}\n")
            gate = preflight._check_capabilities(ws)
            self.assertEqual(gate["status"], preflight.FAIL)
            self.assertIn("scripts/a.py", gate["details"]["unregistered"])

    def test_registered_script_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            write(ws / "scripts" / "a.py", "")
            write(
                ws / "00_HARNESS_CORE" / "AGENT_CAPABILITIES.yaml",
                "capabilities:\n  a:\n    entrypoint: scripts/a.py\n",
            )
            gate = preflight._check_capabilities(ws)
            self.assertEqual(gate["status"], preflight.PASS)

    def test_external_write_without_approval_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            write(
                ws / "00_HARNESS_CORE" / "AGENT_CAPABILITIES.yaml",
                "capabilities:\n  bad:\n    entrypoint: scripts/a.py\n"
                "    external_write: true\n    requires_approval: false\n",
            )
            write(
                ws / "00_HARNESS_CORE" / "AGENT_SAFETY_CONTRACT.yaml",
                "version: 1\n",
            )
            gate = preflight._check_safety(ws)
            self.assertEqual(gate["status"], preflight.FAIL)
            self.assertEqual(gate["details"]["violations"], ["bad"])

    def test_external_write_with_approval_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            write(
                ws / "00_HARNESS_CORE" / "AGENT_CAPABILITIES.yaml",
                "capabilities:\n  ok:\n    entrypoint: scripts/a.py\n"
                "    external_write: true\n    requires_approval: true\n",
            )
            write(
                ws / "00_HARNESS_CORE" / "AGENT_SAFETY_CONTRACT.yaml",
                "version: 1\n",
            )
            gate = preflight._check_safety(ws)
            self.assertEqual(gate["status"], preflight.PASS)


class TestRoutingGate(unittest.TestCase):
    def _write_routes(self, ws: Path, status: str, tasks: int = 0) -> None:
        write(
            ws / "00_HARNESS_CORE" / "model_routing.yaml",
            f"routes:\n  summarize:\n    eval_status: {status}\n",
        )
        golden = {
            "tasks": [
                {
                    "id": f"t{i}",
                    "activity": "summarize",
                    "prompt": "Tóm tắt phễu",
                    "rubric": ["Đúng số", "Nêu baseline"],
                    "must_include": ["baseline"],
                }
                for i in range(tasks)
            ]
        }
        write(
            ws / "07_ANALYTICS" / "eval" / "golden_tasks.yaml",
            json.dumps(golden),
        )
        write(
            ws / "07_ANALYTICS" / "eval" / "scorecard.yaml",
            json.dumps(
                {
                    "threshold": 0.8,
                    "minimum_tasks": 2,
                    "routes": {"summarize": {"score": 0.9, "tasks": tasks}},
                }
            ),
        )

    def test_pending_route_blocks_llm(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            self._write_routes(ws, "pending")
            gate = preflight._check_routing(ws)
            self.assertEqual(gate["status"], preflight.WARN)
            self.assertTrue(gate["blocks_llm"])

    def test_passed_route_with_small_golden_set_blocks_llm(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            self._write_routes(ws, "passed", tasks=3)
            gate = preflight._check_routing(ws)
            self.assertEqual(gate["status"], preflight.WARN)
            self.assertTrue(gate["blocks_llm"])

    def test_passed_route_with_golden_set_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            self._write_routes(ws, "passed", tasks=10)
            gate = preflight._check_routing(ws)
            self.assertEqual(gate["status"], preflight.PASS)


class TestDocsGate(unittest.TestCase):
    def _write_code(self, ws: Path) -> None:
        write(
            ws / "src" / "product_os" / "mcp_server.py",
            "@mcp.tool()\ndef tool_a():\n    pass\n\n"
            "@mcp.tool()\ndef tool_b():\n    pass\n",
        )
        write(
            ws / "src" / "product_os" / "cli.py",
            'DISPATCH = {"cmd_a": lambda root, rest: 0}\n',
        )

    def test_missing_tool_in_routing_index_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            self._write_code(ws)
            write(ws / "00_HARNESS_CORE" / "FAST_ROUTING_INDEX.md", "tool_a\ncmd_a\n")
            gate = preflight._check_docs(ws)
            self.assertEqual(gate["status"], preflight.FAIL)
            self.assertEqual(gate["details"]["missing_tools"], ["tool_b"])

    def test_complete_index_and_readme_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            self._write_code(ws)
            write(ws / "00_HARNESS_CORE" / "FAST_ROUTING_INDEX.md", "tool_a tool_b cmd_a\n")
            write(ws / "README.md", "Product OS exposes 2 MCP tools.\n")
            gate = preflight._check_docs(ws)
            self.assertEqual(gate["status"], preflight.PASS)

    def test_readme_count_mismatch_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            self._write_code(ws)
            write(ws / "00_HARNESS_CORE" / "FAST_ROUTING_INDEX.md", "tool_a tool_b cmd_a\n")
            write(ws / "README.md", "Product OS exposes 1 MCP tools.\n")
            gate = preflight._check_docs(ws)
            self.assertEqual(gate["status"], preflight.WARN)


class TestFreshnessGate(unittest.TestCase):
    def test_unknown_sources_warn(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            write(
                ws / "00_HARNESS_CORE" / "knowledge_freshness.json",
                json.dumps({"summary": {"unknown_count": 3}, "sources": []}),
            )
            gate = preflight._check_freshness(ws)
            self.assertEqual(gate["status"], preflight.WARN)

    def test_clean_sources_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            write(
                ws / "00_HARNESS_CORE" / "knowledge_freshness.json",
                json.dumps({"summary": {}, "sources": []}),
            )
            gate = preflight._check_freshness(ws)
            self.assertEqual(gate["status"], preflight.PASS)


class TestLlmEvalGate(unittest.TestCase):
    def test_pending_route_is_not_usable(self):
        routing = {"routes": {"summarize": {"eval_status": "pending"}}}
        self.assertEqual(llm_client.route_eval_status(routing, "summarize"), "pending")

    def test_missing_eval_status_defaults_to_pending(self):
        routing = {"routes": {"summarize": {}}}
        self.assertEqual(llm_client.route_eval_status(routing, "summarize"), "pending")

    def test_passed_route_is_usable(self):
        routing = {"routes": {"summarize": {"eval_status": "passed"}}}
        self.assertEqual(llm_client.route_eval_status(routing, "summarize"), "passed")


class TestPreflightShape(unittest.TestCase):
    def test_build_returns_all_gates_and_contract_flags(self):
        result = preflight.build_preflight(REPO_ROOT)
        self.assertEqual(len(result["gates"]), 11)
        for key in ("ready", "analysis_allowed", "llm_allowed", "mcp_ready", "next_actions"):
            self.assertIn(key, result)
        self.assertEqual(
            result["ready"],
            result["analysis_allowed"] and not any(g["status"] == preflight.FAIL for g in result["gates"]),
        )


if __name__ == "__main__":
    unittest.main()
