"""Tests cho mặt phẳng thực thi thay đổi ads và registry tenant của portfolio."""

import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from product_os import agent_runtime  # noqa: E402
from product_os.change_sets import (  # noqa: E402
    apply_change_set,
    create_change_set,
    get_change_set,
    preview_change_set,
    rollback_change_set,
)
from product_os.portfolio import list_projects  # noqa: E402


def _approve(db: Path, change_set_id: int) -> None:
    rid = agent_runtime.ensure_session_run(db)
    req = agent_runtime.request_approval(
        db, rid, "apply_change_set", {"change_set_id": change_set_id}
    )
    agent_runtime.resolve_approval(db, req["approval_id"], approve=True, resolved_by="tester")


class TestChangeSets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "analytics.sqlite"
        sqlite3.connect(str(self.db)).close()

    def tearDown(self):
        self.tmp.cleanup()

    def _propose(self, budget_after: float = 110) -> dict:
        return create_change_set(
            self.db, "meta_ads", "update_budget", "camp-1",
            {"before": {"budget": 100}, "after": {"budget": budget_after}},
        )

    def test_budget_change_over_20pct_blocked(self):
        with self.assertRaisesRegex(ValueError, r"20\.0%"):
            self._propose(budget_after=150)

    def test_invalid_platform_and_action_rejected(self):
        with self.assertRaises(ValueError):
            create_change_set(self.db, "tiktok", "update_budget", "x", {})
        with self.assertRaises(ValueError):
            create_change_set(self.db, "meta_ads", "delete_everything", "x", {})

    def test_preview_shows_field_diff(self):
        cs = self._propose()
        preview = preview_change_set(self.db, cs["id"])
        self.assertEqual(preview["fields"], [{"field": "budget", "before": 100, "after": 110}])

    def test_apply_without_approval_denied(self):
        cs = self._propose()
        with self.assertRaisesRegex(ValueError, "change_set_id"):
            apply_change_set(self.db, cs["id"])
        self.assertEqual(get_change_set(self.db, cs["id"])["status"], "PROPOSED")

    def test_apply_dry_run_after_approval(self):
        cs = self._propose()
        _approve(self.db, cs["id"])
        applied = apply_change_set(self.db, cs["id"])
        self.assertEqual(applied["status"], "APPLIED")
        self.assertTrue(applied["dry_run"])
        self.assertTrue(applied["result"]["simulated"])

    def test_apply_twice_rejected(self):
        cs = self._propose()
        _approve(self.db, cs["id"])
        apply_change_set(self.db, cs["id"])
        with self.assertRaisesRegex(ValueError, "APPLIED"):
            apply_change_set(self.db, cs["id"])

    def test_rollback_flow_marks_original(self):
        cs = self._propose()
        _approve(self.db, cs["id"])
        apply_change_set(self.db, cs["id"])
        inverse = rollback_change_set(self.db, cs["id"])
        self.assertEqual(inverse["rollback_of"], cs["id"])
        self.assertEqual(inverse["params"]["after"], {"budget": 100})
        _approve(self.db, inverse["id"])
        apply_change_set(self.db, inverse["id"])
        self.assertEqual(get_change_set(self.db, cs["id"])["status"], "ROLLED_BACK")
        self.assertEqual(get_change_set(self.db, inverse["id"])["status"], "APPLIED")

    def test_live_without_credentials_fail_closed(self):
        cs = self._propose()
        _approve(self.db, cs["id"])
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "thiếu credential"):
                apply_change_set(self.db, cs["id"], live=True)
        self.assertEqual(get_change_set(self.db, cs["id"])["status"], "PROPOSED")

    def test_live_with_credentials_still_not_verified(self):
        cs = self._propose()
        _approve(self.db, cs["id"])
        env = {"META_ACCESS_TOKEN": "test-token"}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaisesRegex(ValueError, "chưa được nghiệm thu"):
                apply_change_set(self.db, cs["id"], live=True)
        self.assertEqual(get_change_set(self.db, cs["id"])["status"], "PROPOSED")


class TestTenantRegistry(unittest.TestCase):
    def test_projects_yaml_defines_tenant_and_members(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ws = root / "shop-a"
            (ws / "07_ANALYTICS" / "data").mkdir(parents=True)
            (ws / "config.yaml").write_text(
                'project:\n  name: "Shop A"\n  owner: "Lan Anh"\n', encoding="utf-8"
            )
            sqlite3.connect(str(ws / "07_ANALYTICS" / "data" / "analytics.sqlite")).close()
            (root / "projects.yaml").write_text(
                "projects:\n"
                "  - id: shop-a\n"
                "    path: shop-a\n"
                "    tenant: acme\n"
                "    owner: Lan Anh\n"
                "    members:\n"
                "      - user: lananh\n"
                "        role: admin\n"
                "      - user: khoa\n"
                "        role: viewer\n"
                "  - id: shop-missing\n"
                "    path: shop-missing\n"
                "    tenant: acme\n",
                encoding="utf-8",
            )
            result = list_projects(str(root))
            self.assertTrue(result["registry"])
            self.assertEqual(result["count"], 2)
            first = result["projects"][0]
            self.assertEqual(first["tenant"], "acme")
            self.assertEqual(first["project_id"], "shop-a")
            self.assertEqual(first["members"][1]["role"], "viewer")
            second = result["projects"][1]
            self.assertEqual(second["dataset"]["mode"], "missing")


if __name__ == "__main__":
    unittest.main()
