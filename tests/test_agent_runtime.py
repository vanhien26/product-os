"""Unit tests cho agent_runtime: tool registry, fingerprint, approval gate.

Bao gồm negative tests cho approval gate: approval của args khác không được
mở khóa tool call hiện tại (fingerprint mismatch phải bị chặn).
"""

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from product_os import agent_runtime  # noqa: E402


class TestToolRegistry(unittest.TestCase):
    def test_registry_covers_all_mcp_tools(self):
        registry = agent_runtime.load_tool_registry()
        self.assertEqual(len(registry), 44)
        for name in ("log_decision", "log_insight", "log_jtbd"):
            self.assertEqual(registry[name]["tier"], "write")
            self.assertTrue(registry[name]["requires_approval"])

    def test_approval_required_set_is_exactly_gated_write_tools(self):
        self.assertEqual(
            agent_runtime.approval_required_tools(),
            {"log_decision", "log_insight", "log_jtbd", "apply_change_set"},
        )

    def test_tool_tier_read_default_and_registry_override(self):
        self.assertEqual(agent_runtime.tool_tier("query_funnel"), "read")
        self.assertEqual(agent_runtime.tool_tier("log_decision"), "write")
        self.assertEqual(agent_runtime.tool_tier("check_ads_action_guard"), "external")
        self.assertEqual(agent_runtime.tool_tier("tool_khong_ton_tai"), "read")


class TestArgsFingerprint(unittest.TestCase):
    def test_same_kwargs_same_fingerprint(self):
        a = agent_runtime.args_fingerprint((), {"x": 1, "y": "a"})
        b = agent_runtime.args_fingerprint((), {"y": "a", "x": 1})
        self.assertEqual(a, b)

    def test_different_args_different_fingerprint(self):
        a = agent_runtime.args_fingerprint((), {"decision_name": "A"})
        b = agent_runtime.args_fingerprint((), {"decision_name": "B"})
        self.assertNotEqual(a, b)

    def test_signature_normalization_positional_equals_kwargs(self):
        def sample(a, b=2):
            return a, b
        pos = agent_runtime.args_fingerprint(("A",), {}, func=sample)
        kw = agent_runtime.args_fingerprint((), {"a": "A"}, func=sample)
        self.assertEqual(pos, kw)

    def test_signature_normalization_includes_defaults(self):
        def sample(a, b=2):
            return a, b
        explicit = agent_runtime.args_fingerprint((), {"a": "A", "b": 2}, func=sample)
        defaulted = agent_runtime.args_fingerprint((), {"a": "A"}, func=sample)
        self.assertEqual(explicit, defaulted)

    def test_raw_fallback_positional_vs_kwargs_diverge(self):
        # Không có func -> fingerprint trên args/kwargs thô (tương thích cũ)
        pos = agent_runtime.args_fingerprint(("A",), {})
        kw = agent_runtime.args_fingerprint((), {"arg0": "A"})
        self.assertNotEqual(pos, kw)


class TestFailClosed(unittest.TestCase):
    def test_missing_registry_falls_back_to_known_write_tools(self):
        saved = agent_runtime._registry_cache
        try:
            agent_runtime._registry_cache = {}
            self.assertEqual(
                agent_runtime.approval_required_tools(),
                {"log_decision", "log_insight", "log_jtbd"},
            )
        finally:
            agent_runtime._registry_cache = saved

    def test_missing_db_denies_gated_tool(self):
        res = agent_runtime.gated_write_check(
            None, "log_decision", (), {"decision_name": "D"}
        )
        self.assertIsNotNone(res)
        self.assertTrue(res["requires_approval"])
        self.assertIn("data mart", res["error"])

    def test_missing_db_allows_read_tool(self):
        self.assertIsNone(
            agent_runtime.gated_write_check(None, "query_funnel", (), {})
        )


class TestGatedWriteCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pos_gate_"))
        self.db = self.tmp / "analytics.sqlite"
        conn = agent_runtime._open(self.db)
        conn.close()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _approve(self, tool, args, kwargs):
        from product_os.agent_runtime import request_approval, resolve_approval
        req = agent_runtime.gated_write_check(self.db, tool, args, kwargs)
        self.assertIsNotNone(req)
        detail = req["approval_request"]["detail"]
        approval = request_approval(self.db, "run-test", tool, detail)
        resolve_approval(self.db, approval["approval_id"], approve=True)

    def test_write_tool_denied_without_approval(self):
        res = agent_runtime.gated_write_check(
            self.db, "log_decision", (), {"decision_name": "D"}
        )
        self.assertIsNotNone(res)
        self.assertTrue(res["requires_approval"])
        self.assertEqual(res["tool"], "log_decision")
        self.assertIn("fingerprint", res["approval_request"]["detail"])

    def test_read_tool_never_gated(self):
        self.assertIsNone(
            agent_runtime.gated_write_check(self.db, "query_funnel", (), {})
        )

    def test_approval_for_different_args_does_not_unlock(self):
        """Negative: approve args A không được mở khóa call args B."""
        self._approve("log_decision", (), {"decision_name": "Phuong an A"})
        res = agent_runtime.gated_write_check(
            self.db, "log_decision", (), {"decision_name": "Phuong an B"}
        )
        self.assertIsNotNone(res)
        self.assertTrue(res["requires_approval"])

    def test_approval_matching_args_unlocks(self):
        self._approve("log_decision", (), {"decision_name": "Plan chinh"})
        self.assertIsNone(
            agent_runtime.gated_write_check(
                self.db, "log_decision", (), {"decision_name": "Plan chinh"}
            )
        )

    def test_rejected_approval_does_not_unlock(self):
        from product_os.agent_runtime import request_approval, resolve_approval
        req = agent_runtime.gated_write_check(
            self.db, "log_insight", (), {"pain_point": "P"}
        )
        detail = req["approval_request"]["detail"]
        approval = request_approval(self.db, "run-test", "log_insight", detail)
        resolve_approval(self.db, approval["approval_id"], approve=False)
        self.assertIsNotNone(
            agent_runtime.gated_write_check(
                self.db, "log_insight", (), {"pain_point": "P"}
            )
        )


if __name__ == "__main__":
    unittest.main()
