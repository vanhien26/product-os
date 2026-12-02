"""Unit tests cho init_workspace (copy mode cho uvx/pipx vs symlink mode)."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from product_os.init_workspace import is_ephemeral_env, scaffold_workspace  # noqa: E402
from product_os.workspace import KERNEL_ROOT  # noqa: E402


class TestInitWorkspace(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pos_init_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_ephemeral_env_detection(self):
        self.assertTrue(is_ephemeral_env(Path("/Users/u/.cache/uv/archive-v0/abc/product_os/kernel")))
        self.assertTrue(is_ephemeral_env(Path("/tmp/pipx-xyz/lib/product_os/kernel")))
        self.assertFalse(is_ephemeral_env(Path("/Users/u/code/product_os/src/product_os/kernel")))

    def test_copy_mode_creates_real_files_no_symlinks(self):
        ws = self.tmp / ".product-os"
        scaffold_workspace(ws, kernel=KERNEL_ROOT, copy=True)

        self.assertTrue((ws / "config.yaml").is_file())
        self.assertFalse((ws / "scripts").is_symlink())
        self.assertTrue((ws / "scripts" / "track_decisions.py").is_file())
        self.assertFalse((ws / "07_ANALYTICS" / "schema.sql").is_symlink())
        self.assertTrue((ws / "07_ANALYTICS" / "schema.sql").is_file())
        self.assertFalse((ws / "00_HARNESS_CORE" / "FAST_ROUTING_INDEX.md").is_symlink())
        self.assertTrue((ws / "00_HARNESS_CORE" / "FAST_ROUTING_INDEX.md").is_file())

    def test_symlink_mode_creates_symlinks(self):
        ws = self.tmp / ".product-os-sym"
        scaffold_workspace(ws, kernel=KERNEL_ROOT, copy=False)

        self.assertTrue((ws / "scripts").is_symlink())
        self.assertTrue((ws / "07_ANALYTICS" / "schema.sql").is_symlink())
        self.assertTrue((ws / "00_HARNESS_CORE" / "FAST_ROUTING_INDEX.md").is_symlink())


if __name__ == "__main__":
    unittest.main()
