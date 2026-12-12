"""Portfolio nhiều dự án cho Marketer: liệt kê workspace con kèm trạng thái vận hành.

Mỗi dự án là một workspace độc lập (config.yaml + 07_ANALYTICS). Module chỉ đọc:
tên dự án, owner, dataset, quyết định đang mở và sức khỏe Knowledge Base
(knowledge_freshness.json nếu có). Không gộp dữ liệu giữa các dự án.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from .preflight import _dataset_info
from .workspace import _is_workspace


def discover_project_dirs(root: Path) -> list[Path]:
    """Root truyền vào chính là workspace, hoặc chứa các thư mục con là workspace."""
    root = root.expanduser().resolve()
    found: list[Path] = []
    if _is_workspace(root):
        found.append(root)
    if root.is_dir():
        for child in sorted(root.iterdir()):
            if child.is_dir() and _is_workspace(child):
                found.append(child)
    seen: set[Path] = set()
    unique: list[Path] = []
    for p in found:
        if p not in seen:
            seen.add(p)
            unique.append(p)
    return unique


def _project_meta(ws: Path) -> dict[str, Any]:
    cfg_raw = ""
    cfg: dict[str, Any] = {}
    cfg_path = ws / "config.yaml"
    if cfg_path.is_file():
        cfg_raw = cfg_path.read_text(encoding="utf-8")
        try:
            cfg = yaml.safe_load(cfg_raw) or {}
        except yaml.YAMLError:
            cfg = {}
    proj = cfg.get("project") or {}
    if not isinstance(proj, dict):
        proj = {"name": str(proj)}
    return {
        "name": proj.get("name") or ws.name,
        "owner": proj.get("owner") or "",
        "version": proj.get("version") or "",
        "domain": proj.get("domain") or "",
        "is_template": "{{" in cfg_raw,
    }


def _decisions_summary(ws: Path) -> dict[str, int]:
    db = ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
    out = {"in_progress": 0, "overdue": 0}
    if not db.is_file():
        return out
    try:
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='decision_audit_trail'"
            ).fetchone()
            if not exists:
                return out
            r1 = conn.execute(
                "SELECT COUNT(*) FROM decision_audit_trail WHERE status='IN_PROGRESS'"
            ).fetchone()
            r2 = conn.execute(
                "SELECT COUNT(*) FROM decision_audit_trail "
                "WHERE status='IN_PROGRESS' AND review_date < ?",
                (date.today().isoformat(),),
            ).fetchone()
            out["in_progress"] = int(r1[0]) if r1 else 0
            out["overdue"] = int(r2[0]) if r2 else 0
        finally:
            conn.close()
    except sqlite3.Error:
        return out
    return out


def _knowledge_summary(ws: Path) -> dict[str, Any] | None:
    path = ws / "00_HARNESS_CORE" / "knowledge_freshness.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    sources = payload.get("sources") or []
    if sources:
        statuses = [str(s.get("status")) for s in sources]
        return {
            "total": len(sources),
            "stale": statuses.count("stale"),
            "unknown": statuses.count("unknown"),
            "reference_date": payload.get("reference_date"),
        }
    summary = payload.get("summary") or {}
    return {
        "total": None,
        "stale": int(summary.get("stale_count", 0) or 0),
        "unknown": int(summary.get("unknown_count", 0) or 0),
        "reference_date": payload.get("reference_date"),
    }


def summarize_project(ws: Path) -> dict[str, Any]:
    info = _dataset_info(ws)
    return {
        "path": str(ws),
        **_project_meta(ws),
        "dataset": {
            "mode": info.get("mode"),
            "exists": info.get("exists"),
            "last_ingest_at": info.get("last_ingest_at"),
        },
        "decisions": _decisions_summary(ws),
        "knowledge_base": _knowledge_summary(ws),
    }


def _load_registry(root: Path) -> list[dict[str, Any]] | None:
    """Đọc projects.yaml (mô hình hosted): tenant, owner, members theo từng dự án.

    Cấu trúc: {projects: [{id, path, tenant, owner, members: [{user, role}]}]}
    Trả None khi không có registry (dùng discovery thư mục như cũ).
    """
    registry_path = Path(
        os.environ.get("PRODUCT_OS_PROJECTS_REGISTRY", "")
    ).expanduser() if os.environ.get("PRODUCT_OS_PROJECTS_REGISTRY") else root / "projects.yaml"
    if not registry_path.is_file():
        return None
    try:
        data = yaml.safe_load(registry_path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return None
    entries = data.get("projects") if isinstance(data, dict) else data
    if not isinstance(entries, list):
        return None
    return [e for e in entries if isinstance(e, dict) and e.get("path")]


def list_projects(projects_dir: str = "") -> dict[str, Any]:
    """Liệt kê dự án dưới thư mục gốc (arg > env PRODUCT_OS_PROJECTS_DIR > cwd).

    Có projects.yaml thì dùng registry tenant (hosted); không có thì discovery
    thư mục con là workspace. Mỗi dự án luôn kèm tenant/owner/members để tầng
    hosted đối chiếu phân quyền ở bước sau.
    """
    root_raw = projects_dir or os.environ.get("PRODUCT_OS_PROJECTS_DIR", "")
    root = Path(root_raw).expanduser().resolve() if root_raw else Path.cwd().resolve()

    registry = _load_registry(root)
    if registry is not None:
        projects: list[dict[str, Any]] = []
        for entry in registry:
            raw_path = Path(str(entry["path"])).expanduser()
            ws = raw_path if raw_path.is_absolute() else (root / raw_path).resolve()
            if _is_workspace(ws):
                summary = summarize_project(ws)
            else:
                summary = {
                    "path": str(ws), "name": str(entry.get("id") or ws.name),
                    "owner": "", "version": "", "domain": "", "is_template": False,
                    "dataset": {"mode": "missing", "exists": False, "last_ingest_at": None},
                    "decisions": {"in_progress": 0, "overdue": 0},
                    "knowledge_base": None,
                }
            summary["project_id"] = str(entry.get("id") or "")
            summary["tenant"] = str(entry.get("tenant") or "")
            if entry.get("owner"):
                summary["owner"] = str(entry["owner"])
            summary["members"] = entry.get("members") or []
            projects.append(summary)
        return {"root": str(root), "count": len(projects), "registry": True, "projects": projects}

    projects = []
    for ws in discover_project_dirs(root):
        summary = summarize_project(ws)
        summary["project_id"] = ""
        summary["tenant"] = ""
        summary["members"] = []
        projects.append(summary)
    return {"root": str(root), "count": len(projects), "registry": False, "projects": projects}
