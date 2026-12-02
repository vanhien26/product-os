"""Dual-root resolver: KERNEL (code/SSOT, read-only shared) vs WORKSPACE (instance data).

KERNEL_ROOT: thư mục chứa toàn bộ assets (scripts, packs, contracts, schema).
WORKSPACE_ROOT: thư mục instance do `product-os init` tạo (.product-os/), chứa
config.yaml, data, decision log, reports. Fallback = KERNEL_ROOT (dev/self-host).
"""
from __future__ import annotations

import os
from pathlib import Path

KERNEL_ROOT = Path(__file__).resolve().parent

_INSTANCE_MARKERS = ("config.yaml", "07_ANALYTICS", ".product-os")


def _looks_like_workspace(p: Path) -> bool:
    return (p / "config.yaml").is_file() or (p / "07_ANALYTICS").is_dir()


def workspace_root() -> Path:
    for var in ("PRODUCT_OS_WORKSPACE", "PRODUCT_OS_ROOT"):
        v = os.environ.get(var)
        if v:
            return Path(v).expanduser().resolve()
    cwd = Path.cwd().resolve()
    for cand in (cwd / ".product-os", cwd / "product-os", cwd):
        if _looks_like_workspace(cand):
            return cand
    if KERNEL_ROOT.is_relative_to(cwd):
        return KERNEL_ROOT
    return cwd


WS_ROOT = workspace_root()


def repo_src_candidates() -> list:
    """src/ của repo checkout (dev mode). Rỗng khi kernel nằm trong site-packages."""
    try:
        cand = KERNEL_ROOT.parents[2] / "src"
    except IndexError:
        return []
    return [cand] if cand.is_dir() else []
