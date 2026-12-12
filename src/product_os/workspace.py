"""Workspace resolution dùng chung cho CLI và MCP server.

Workspace = thư mục instance chứa config.yaml + 07_ANALYTICS/ (thường là
.product-os/ do `product-os init` tạo). Kernel (code + SSOT) nằm trong
package product_os.kernel và được resolve riêng.

Tìm theo thứ tự: root_arg > $PRODUCT_OS_WORKSPACE > $PRODUCT_OS_ROOT >
./.product-os > ./product-os > . > kernel (dev/self-host).
"""

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

import yaml

KERNEL_ROOT = Path(__file__).resolve().parent / "kernel"


def _is_workspace(c: Path) -> bool:
    return (c / "config.yaml").is_file() and (c / "07_ANALYTICS").is_dir()


def find_workspace(root_arg: str = "") -> Optional[Path]:
    candidates = []
    if root_arg:
        candidates.append(Path(root_arg))
    for var in ("PRODUCT_OS_WORKSPACE", "PRODUCT_OS_ROOT"):
        if os.environ.get(var):
            candidates.append(Path(os.environ[var]))
    cwd = Path.cwd().resolve()
    candidates += [cwd / ".product-os", cwd / "product-os", cwd]
    # Dev/self-host: chỉ fallback kernel khi cwd nằm trong repo checkout chứa nó
    if KERNEL_ROOT.is_relative_to(cwd):
        candidates.append(KERNEL_ROOT)
    for c in candidates:
        c = c.expanduser().resolve()
        if _is_workspace(c):
            return c
    return None


def collect_index_coverage(ws: Path, only_issues: bool = True, limit: int = 20) -> dict:
    db_path = ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
    if not db_path.is_file():
        return {"total_urls": 0, "passed": 0, "issues_count": 0, "rows": []}
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute("""
            SELECT f.url, f.verdict, f.coverage_state, f.page_fetch_state, f.date
            FROM fact_index_daily f
            INNER JOIN (
                SELECT url, MAX(date) AS max_date FROM fact_index_daily GROUP BY url
            ) m ON f.url = m.url AND f.date = m.max_date
            ORDER BY f.date DESC, f.url ASC
        """).fetchall()]
    except sqlite3.Error:
        rows = []
    finally:
        conn.close()
    passed = sum(1 for r in rows if r.get("verdict") == "PASS")
    filtered = [r for r in rows if (not only_issues or r.get("verdict") != "PASS")][:limit]
    return {"total_urls": len(rows), "passed": passed, "issues_count": len(rows) - passed, "rows": filtered}


def collect_web_health_summary(ws: Path) -> dict:
    out = {"web_scan": None, "cwv": None}
    scan_path = ws / "reports" / "web_scan.json"
    if scan_path.is_file():
        try:
            sc = json.loads(scan_path.read_text(encoding="utf-8"))
            issues = sc.get("issues") or []
            out["web_scan"] = {
                "website_url": sc.get("website_url"),
                "scanned_at": sc.get("scanned_at"),
                "pages_scanned": sc.get("pages_scanned"),
                "issues_count": len(issues),
                "top_issues": [{"code": i.get("code"), "severity": i.get("severity"), "url": i.get("url")}
                               for i in issues[:10]],
            }
        except Exception:
            pass
    cwv_path = ws / "reports" / "cwv.json"
    if cwv_path.is_file():
        try:
            cwv = json.loads(cwv_path.read_text(encoding="utf-8"))
            res = cwv.get("results") or []
            out["cwv"] = {
                "generated_at": cwv.get("generated_at"),
                "urls_checked": len(res),
                "results": [
                    {
                        "url": r.get("url"),
                        "strategy": r.get("strategy"),
                        "ok": r.get("ok"),
                        "perf": (r.get("scores") or {}).get("performance"),
                        "lcp": (r.get("field") or {}).get("lcp") or (r.get("lab") or {}).get("lcp"),
                        "cls": (r.get("field") or {}).get("cls") or (r.get("lab") or {}).get("cls"),
                    }
                    for r in res[:10]
                ],
            }
        except Exception:
            pass
    return out


def collect_session_context(ws: Path) -> dict:
    cfg_path = ws / "config.yaml"
    cfg_raw = cfg_path.read_text(encoding="utf-8") if cfg_path.is_file() else ""
    try:
        cfg = yaml.safe_load(cfg_raw) or {}
    except Exception:
        cfg = {}
    proj = cfg.get("project") or {}
    if not isinstance(proj, dict):
        proj = {"name": str(proj)}
    is_template = "{{" in cfg_raw

    db_path = ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
    mode, last_ingest = "empty", None
    in_progress, overdue = 0, 0
    if db_path.is_file():
        conn = sqlite3.connect(str(db_path))
        try:
            meta = dict(conn.execute("SELECT key, value FROM meta").fetchall())
            mode = meta.get("dataset_mode", "empty")
            last_ingest = meta.get("last_ingest_at")
            today = datetime.now().strftime("%Y-%m-%d")
            r1 = conn.execute("SELECT COUNT(*) FROM decision_audit_trail WHERE status='IN_PROGRESS'").fetchone()
            in_progress = r1[0] if r1 else 0
            r2 = conn.execute(
                "SELECT COUNT(*) FROM decision_audit_trail WHERE status='IN_PROGRESS' AND review_date < ?",
                (today,),
            ).fetchone()
            overdue = r2[0] if r2 else 0
        except sqlite3.Error:
            pass
        finally:
            conn.close()

    from .preflight import build_preflight

    return {
        "workspace": str(ws),
        "is_template": is_template,
        "project": {"name": proj.get("name"), "domain": proj.get("domain"), "website_url": proj.get("website_url")},
        "dataset": {"dataset_mode": mode, "last_ingest_at": last_ingest},
        "decisions": {"in_progress": in_progress, "overdue": overdue},
        "web_health": collect_web_health_summary(ws),
        "preflight": build_preflight(ws),
    }
