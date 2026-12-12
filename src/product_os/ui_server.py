"""Local Web UI server cho Product OS (`product-os ui`).

Chạy hoàn toàn bằng Python stdlib (ThreadingHTTPServer + sqlite3),
không cần Node.js hay build frontend riêng.

Bảo mật:
- Mọi endpoint (kể cả "/") yêu cầu token: URL dạng /?token=XXX, frontend
  gửi lại qua header X-ProductOS-Token. Custom header không gửi được
  cross-origin nếu không qua CORS preflight (server không emit CORS),
  nên các POST mutation miễn nhiễm CSRF.
- Bind non-loopback (0.0.0.0/LAN) bắt buộc cờ --allow-remote; token auth
  vẫn luôn bật. Khuyến nghị reverse proxy + TLS nếu expose ra ngoài.
- Rate limit đơn giản per-IP cho /api/* (chống brute-force token và spam POST).
"""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import subprocess
import sys
import time
import traceback
import webbrowser
from collections import defaultdict, deque
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from . import gsc_growth, memory
from .workspace import KERNEL_ROOT, collect_session_context, find_workspace

UI_HTML_PATH = Path(__file__).resolve().parent / "ui_app.html"
PRD_DIR = KERNEL_ROOT / "06_PRD_SPECS"

LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}

# Rate limit: (window_seconds, max_requests) theo method
_RATE = {"GET": (60.0, 240), "POST": (60.0, 60)}
_buckets: dict[tuple[str, str], deque[float]] = defaultdict(deque)


def _rate_limited(key: str, method: str) -> bool:
    window, limit = _RATE.get(method, (60.0, 120))
    now = time.monotonic()
    q = _buckets[(key, method)]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        return True
    q.append(now)
    return False


def _db_path(ws: Path) -> Path:
    return ws / "07_ANALYTICS" / "data" / "analytics.sqlite"


def _connect_rw(ws: Path) -> sqlite3.Connection:
    db = _db_path(ws)
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db, timeout=10)
    conn.row_factory = sqlite3.Row
    # Scale: WAL cho phép reader song song với 1 writer; busy_timeout tránh
    # 'database is locked' khi 2 request POST ghi cùng lúc (ThreadingHTTPServer).
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _connect_ro(ws: Path) -> sqlite3.Connection | None:
    db = _db_path(ws)
    if not db.is_file():
        return None
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    return row is not None


def _read_json_file(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


# ---------------------------------------------------------------- read models


def _funnel_summary(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    if not _table_exists(conn, "fact_funnel_daily") or not _table_exists(conn, "dim_features"):
        return []
    rows = [dict(r) for r in conn.execute("""
        SELECT f.feature_id, f.feature_name, f.category,
               SUM(d.step_1_visits) visits, SUM(d.step_2_engagements) engagements,
               SUM(d.step_3_conversions) conversions,
               SUM(d.step_4_value_events) value_events,
               SUM(d.revenue_vnd) revenue
        FROM dim_features f LEFT JOIN fact_funnel_daily d
          ON f.feature_id = d.feature_id
        GROUP BY f.feature_id ORDER BY visits DESC""")]
    for r in rows:
        v = r.get("visits") or 0
        e = r.get("engagements") or 0
        c = r.get("conversions") or 0
        r["engagement_cvr_pct"] = round(e / v * 100, 2) if v else None
        r["conversion_cvr_pct"] = round(c / v * 100, 2) if v else None
    return rows


def _top_search(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    if not _table_exists(conn, "fact_search_daily"):
        return []
    try:
        return [dict(r) for r in conn.execute("""
            SELECT keyword, SUM(clicks) clicks, SUM(impressions) impressions,
                   ROUND(100.0 * SUM(clicks) / NULLIF(SUM(impressions), 0), 2) ctr,
                   ROUND(SUM(position * impressions) / NULLIF(SUM(impressions), 0), 1) avg_position
            FROM fact_search_daily GROUP BY keyword
            ORDER BY impressions DESC LIMIT ?""", (limit,))]
    except sqlite3.Error:
        return []


def _get_overview(ws: Path) -> dict[str, Any]:
    ctx = collect_session_context(ws)
    features: list[dict[str, Any]] = []
    funnel: list[dict[str, Any]] = []
    search: list[dict[str, Any]] = []
    insights: list[dict[str, Any]] = []
    decisions: list[dict[str, Any]] = []

    conn = _connect_ro(ws)
    if conn is not None:
        try:
            if _table_exists(conn, "dim_features"):
                features = [dict(r) for r in conn.execute(
                    "SELECT feature_id, feature_name, status FROM dim_features ORDER BY feature_id")]
            funnel = _funnel_summary(conn)
            search = _top_search(conn)
            if _table_exists(conn, "customer_insights"):
                insights = [dict(r) for r in conn.execute(
                    "SELECT * FROM customer_insights ORDER BY id DESC LIMIT 20")]
            if _table_exists(conn, "decision_audit_trail"):
                decisions = [dict(r) for r in conn.execute(
                    "SELECT * FROM decision_audit_trail ORDER BY id DESC LIMIT 50")]
        finally:
            conn.close()

    return {
        "context": ctx,
        "features": features,
        "funnel": funnel,
        "top_search": search,
        "insights": insights,
        "decisions": decisions,
    }


def _get_opportunities(ws: Path) -> dict[str, Any]:
    """SEO/Growth opportunities: action queue + scan + CWV + index + GSC growth."""
    out: dict[str, Any] = {"action_queue": None, "cwv": None, "index_coverage": None,
                           "striking_distance": None, "cannibalization": None,
                           "content_decay": None, "scan_issues": None}

    queue_path = ws / "reports" / "action_queue.json"
    if queue_path.is_file():
        q = _read_json_file(queue_path, {})
        out["action_queue"] = {
            "website_url": q.get("website_url"),
            "scanned_at": q.get("scanned_at"),
            "items": q.get("items", []),
        }

    cwv_path = ws / "reports" / "cwv.json"
    if cwv_path.is_file():
        c = _read_json_file(cwv_path, {})
        res = c.get("results") or []
        out["cwv"] = {
            "generated_at": c.get("generated_at"),
            "failing": [r for r in res if r.get("ok") is False][:20],
            "total": len(res),
        }

    from .workspace import collect_index_coverage
    out["index_coverage"] = collect_index_coverage(ws, only_issues=True, limit=20)

    scan_path = ws / "reports" / "web_scan.json"
    if scan_path.is_file():
        sc = _read_json_file(scan_path, {})
        issues = sc.get("issues") or []
        by_sev: dict[str, int] = {}
        for i in issues:
            by_sev[i.get("severity") or "unknown"] = by_sev.get(i.get("severity") or "unknown", 0) + 1
        out["scan_issues"] = {"total": len(issues), "by_severity": by_sev,
                              "top": issues[:15]}

    conn = _connect_ro(ws)
    if conn is not None:
        try:
            if _table_exists(conn, "fact_search_daily"):
                from . import gsc_growth
                out["striking_distance"] = gsc_growth.find_striking_distance(conn, days=28, limit=15)
                out["cannibalization"] = gsc_growth.find_seo_cannibalization(conn, days=28, limit=15)
                out["content_decay"] = gsc_growth.find_content_decay(conn, window_days=28, limit=15)
        except Exception:
            pass
        finally:
            conn.close()
    return out


def _get_data_health(ws: Path) -> dict[str, Any]:
    """Data health: preflight gates + table counts + freshness + ingest meta."""
    from .preflight import build_preflight
    health: dict[str, Any] = {"preflight": build_preflight(ws), "tables": {},
                              "meta": {}, "freshness": None}

    fresh_json = ws / "00_HARNESS_CORE" / "knowledge_freshness.json"
    if not fresh_json.is_file():
        fresh_json = ws / "reports" / "knowledge_freshness.json"
    if fresh_json.is_file():
        f = _read_json_file(fresh_json, {})
        health["freshness"] = {
            "generated_at": f.get("generated_at"),
            "summary": f.get("summary") or f.get("counts"),
            "stale": [s for s in (f.get("sources") or f.get("results") or [])
                      if isinstance(s, dict) and s.get("status") in ("stale", "missing", "unknown")][:20],
        }

    conn = _connect_ro(ws)
    if conn is not None:
        try:
            for (name,) in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ):
                try:
                    cnt = conn.execute(f"SELECT COUNT(*) FROM \"{name}\"").fetchone()[0]
                    health["tables"][name] = cnt
                except sqlite3.Error:
                    health["tables"][name] = None
            if _table_exists(conn, "meta"):
                health["meta"] = {r["key"]: r["value"] for r in
                                  conn.execute("SELECT key, value FROM meta")}
        finally:
            conn.close()
    return health


def _get_action_queue(ws: Path) -> dict[str, Any]:
    q = _read_json_file(ws / "reports" / "action_queue.json", {})
    out = {"website_url": q.get("website_url"), "scanned_at": q.get("scanned_at"),
           "scope": q.get("scope"), "items": q.get("items", [])}
    conn = _connect_ro(ws)
    if conn is not None:
        try:
            out["audit"] = [
                dict(r) for r in conn.execute(
                    "SELECT logged_at, item_index, item_label, changes, actor "
                    "FROM action_queue_audit ORDER BY id DESC LIMIT 20")
            ]
        except sqlite3.Error:
            pass
        finally:
            conn.close()
    return out


def _update_action_queue_item(ws: Path, index: int, body: dict[str, Any],
                              actor: str = "ui") -> tuple[int, dict[str, Any]]:
    path = ws / "reports" / "action_queue.json"
    q = _read_json_file(path, {})
    items = q.get("items") or []
    if not (0 <= index < len(items)):
        return 404, {"error": f"Item #{index} không tồn tại."}
    allowed = {"status", "owner", "review_date"}
    item = items[index]
    changes = []
    for k, v in body.items():
        if k in allowed and item.get(k) != v:
            changes.append({"field": k, "old": item.get(k), "new": v})
            item[k] = v
    q["items"] = items
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(q, ensure_ascii=False, indent=2), encoding="utf-8")

    # Ghi audit trail vào data mart (bảng có thể chưa tồn tại trên workspace cũ)
    if changes:
        conn = _connect_rw(ws)
        try:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS action_queue_audit (
                       id INTEGER PRIMARY KEY AUTOINCREMENT,
                       logged_at TEXT NOT NULL, item_index INTEGER NOT NULL,
                       item_label TEXT DEFAULT '', changes TEXT NOT NULL,
                       actor TEXT DEFAULT 'ui')""")
            conn.execute(
                "INSERT INTO action_queue_audit (logged_at, item_index, item_label, changes, actor) "
                "VALUES (?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), index,
                 str(item.get("title") or item.get("code") or item.get("url") or "")[:200],
                 json.dumps(changes, ensure_ascii=False), actor))
            conn.commit()
        except sqlite3.Error:
            pass
        finally:
            conn.close()

    return 200, {"updated": index, "item": item, "changes": changes}


def _get_prd(ws: Path) -> dict[str, Any]:
    out: dict[str, Any] = {"template": None, "sample": None, "files": []}
    for f in sorted(PRD_DIR.glob("*.md")) if PRD_DIR.is_dir() else []:
        out["files"].append(f.name)
        if f.name == "PRD_MASTER_TEMPLATE.md":
            out["template"] = f.read_text(encoding="utf-8")[:20000]
        elif f.name == "sample_feature_prd.md":
            out["sample"] = f.read_text(encoding="utf-8")[:20000]
    return out


def _prd_brief(ws: Path, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    problem = str(body.get("problem", "")).strip()
    if not problem:
        return 400, {"error": "Cần problem (mô tả vấn đề cần PRD)."}
    conn = _connect_ro(ws)
    if conn is None:
        return 400, {"error": "Chưa có data mart - chạy product-os setup trước."}
    try:
        try:
            from .product_intel import generate_prd_brief
        except ImportError:
            return 501, {"error": "product_intel chưa khả dụng trong bản cài này."}
        res = generate_prd_brief(conn, problem=problem,
                                  feature_key=str(body.get("feature_key", "")).strip(),
                                  days=int(body.get("days", 28) or 28))
        return 200, res
    finally:
        conn.close()


def _ensure_experiments_table(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS experiments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        hypothesis TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'PLANNING',
        decision_id INTEGER DEFAULT NULL,
        result_notes TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)""")


def _get_experiments(ws: Path) -> dict[str, Any]:
    conn = _connect_rw(ws)
    try:
        _ensure_experiments_table(conn)
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM experiments ORDER BY id DESC LIMIT 100")]
        return {"experiments": rows}
    finally:
        conn.close()


def _create_experiment(ws: Path, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    name = str(body.get("name", "")).strip()
    if not name:
        return 400, {"error": "Cần name (tên experiment)."}
    now = datetime.now().strftime("%Y-%m-%d")
    conn = _connect_rw(ws)
    try:
        _ensure_experiments_table(conn)
        with conn:
            cur = conn.execute(
                "INSERT INTO experiments (name, hypothesis, status, decision_id, created_at, updated_at) "
                "VALUES (?,?, 'PLANNING', ?, ?, ?)",
                (name, str(body.get("hypothesis", "")).strip(),
                 body.get("decision_id") or None, now, now))
            new_id = cur.lastrowid
        return 201, {"id": new_id}
    except sqlite3.Error as e:
        return 500, {"error": str(e)}
    finally:
        conn.close()


def _update_experiment(ws: Path, exp_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    conn = _connect_rw(ws)
    try:
        _ensure_experiments_table(conn)
        row = conn.execute("SELECT id FROM experiments WHERE id=?", (exp_id,)).fetchone()
        if not row:
            return 404, {"error": f"Không tìm thấy experiment #{exp_id}."}
        fields = {k: body[k] for k in ("name", "hypothesis", "status", "decision_id", "result_notes") if k in body}
        if not fields:
            return 400, {"error": "Không có field nào để cập nhật."}
        if "status" in fields and fields["status"] not in ("PLANNING", "RUNNING", "CONCLUDED", "STOPPED"):
            return 400, {"error": "status phải là PLANNING|RUNNING|CONCLUDED|STOPPED."}
        sets = ", ".join(f"{k}=?" for k in fields)
        with conn:
            conn.execute(f"UPDATE experiments SET {sets}, updated_at=? WHERE id=?",
                         (*fields.values(), datetime.now().strftime("%Y-%m-%d"), exp_id))
        return 200, {"id": exp_id, "updated": list(fields)}
    finally:
        conn.close()


def _get_decisions(ws: Path) -> dict[str, Any]:
    conn = _connect_ro(ws)
    rows: list[dict[str, Any]] = []
    if conn is not None:
        try:
            if _table_exists(conn, "decision_audit_trail"):
                rows = [dict(r) for r in conn.execute(
                    "SELECT * FROM decision_audit_trail ORDER BY id DESC LIMIT 100")]
        finally:
            conn.close()
    summary: dict[str, int] = {}
    for r in rows:
        s = r.get("status") or "UNKNOWN"
        summary[s] = summary.get(s, 0) + 1
    return {"decisions": rows, "summary": summary}


def _create_decision(ws: Path, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    name = str(body.get("decision_name", "")).strip()
    metric = str(body.get("metric_name", "")).strip()
    if not name or not metric:
        return 400, {"error": "Cần decision_name và metric_name."}

    direction = str(body.get("metric_direction", "higher")).strip() or "higher"
    if direction not in ("higher", "lower"):
        return 400, {"error": "metric_direction chỉ nhận 'higher' hoặc 'lower'."}

    try:
        baseline = float(body.get("baseline_val", 0))
        target = float(body.get("target_val", 0))
    except (TypeError, ValueError):
        return 400, {"error": "baseline_val và target_val phải là số."}

    review_date = str(body.get("review_date", "")).strip()
    if not review_date:
        return 400, {"error": "Cần review_date (YYYY-MM-DD)."}

    notes = str(body.get("notes", "")).strip()
    domain = str(body.get("domain", "")).strip() or "general"
    feature_key = str(body.get("feature_key", "")).strip()
    raw_iids = body.get("insight_ids") or []
    insight_ids = [int(x) for x in raw_iids if str(x).strip().isdigit()]
    sup_raw = body.get("supersedes_decision_id")
    supersedes_id = int(sup_raw) if sup_raw not in (None, "", 0, "0") else None

    logged_at = datetime.now().strftime("%Y-%m-%d")
    conn = _connect_rw(ws)
    try:
        with conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS decision_audit_trail (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                logged_at TEXT NOT NULL, domain TEXT NOT NULL,
                decision_name TEXT NOT NULL, metric_name TEXT NOT NULL,
                metric_direction TEXT NOT NULL DEFAULT 'higher',
                metric_sql TEXT DEFAULT '', baseline_val REAL NOT NULL,
                target_val REAL NOT NULL, actual_val REAL DEFAULT NULL,
                review_date TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'IN_PROGRESS',
                notes TEXT DEFAULT '')""")
            cur = conn.execute(
                """INSERT INTO decision_audit_trail
                   (logged_at, domain, decision_name, metric_name, metric_direction,
                    metric_sql, baseline_val, target_val, review_date, status, notes)
                   VALUES (?,?,?,?,?,'',?,?,?,'IN_PROGRESS',?)""",
                (logged_at, domain, name, metric, direction, baseline, target, review_date, notes),
            )
            new_id = cur.lastrowid
        memory.sync_decision_node(
            conn,
            decision_id=new_id,
            decision_name=name,
            metric_name=metric,
            baseline_val=baseline,
            target_val=target,
            status="IN_PROGRESS",
            logged_at=logged_at,
            notes=notes,
            feature_key=feature_key,
            insight_ids=insight_ids,
            supersedes_decision_id=supersedes_id,
        )
    finally:
        conn.close()

    return 201, {"id": new_id, "status": "IN_PROGRESS"}


def _close_decision(ws: Path, decision_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    try:
        actual = float(body["actual_val"])
    except (KeyError, TypeError, ValueError):
        return 400, {"error": "Cần actual_val là số hợp lệ."}

    conn = _connect_rw(ws)
    try:
        if not _table_exists(conn, "decision_audit_trail"):
            return 404, {"error": "Chưa có bảng decision_audit_trail."}
        row = conn.execute(
            "SELECT id, target_val, metric_direction FROM decision_audit_trail WHERE id = ?",
            (decision_id,),
        ).fetchone()
        if not row:
            return 404, {"error": f"Không tìm thấy quyết định #{decision_id}."}
        direction = row["metric_direction"] or "higher"
        achieved = (actual <= row["target_val"]) if direction == "lower" else (actual >= row["target_val"])
        new_status = "ACHIEVED" if achieved else "MISSED"
        with conn:
            conn.execute(
                "UPDATE decision_audit_trail SET actual_val = ?, status = ? WHERE id = ?",
                (actual, new_status, decision_id),
            )
        memory.update_decision_status(conn, decision_id, new_status, actual)
    finally:
        conn.close()

    return 200, {"id": decision_id, "actual_val": actual, "status": new_status}


def _get_content_lifecycle(ws: Path) -> dict[str, Any]:
    """Tổng hợp dữ liệu Scale - Refresh - Merge - Prune từ GSC SQLite."""
    conn = _connect_ro(ws)
    if conn is None:
        return {"has_data": False, "items": [], "counts": {"scale": 0, "refresh": 0, "merge": 0, "prune": 0}}
    try:
        items: list[dict[str, Any]] = []
        # 1. Striking Distance -> Scale
        sd = gsc_growth.find_striking_distance(conn, days=28, min_impressions=50, limit=30)
        for row in sd.get("keywords", []):
            items.append({
                "url": row.get("top_page") or "/",
                "keyword": row.get("keyword"),
                "action": "Scale",
                "clicks": row.get("clicks", 0),
                "impressions": row.get("impressions", 0),
                "position": row.get("avg_position", 0),
                "reason": f"Hạng {row.get('avg_position')} với {row.get('impressions')} lượt hiển thị, CTR thấp ({row.get('ctr', 0)}%)",
                "next_step": "Bổ sung thực thể, FAQ và 3-5 internal link để đẩy vào Top 1-3.",
                "target_url": "",
            })

        # 2. Cannibalization -> Merge
        cann = gsc_growth.find_seo_cannibalization(conn, days=28, min_impressions=50, limit=25)
        for row in cann.get("keywords", []):
            pages = row.get("pages") or []
            primary = pages[0].get("page", "") if pages else ""
            secondary = ", ".join(p.get("page", "") for p in pages[1:3])
            items.append({
                "url": secondary or primary,
                "keyword": row.get("keyword"),
                "action": "Merge",
                "clicks": sum(p.get("clicks", 0) for p in pages),
                "impressions": sum(p.get("impressions", 0) for p in pages),
                "position": pages[0].get("avg_position", 0) if pages else 0,
                "reason": f"{row.get('url_count', 2)} URL cùng tranh 1 từ khóa",
                "next_step": "Gộp nội dung vào URL chính và Redirect 301 các URL phụ.",
                "target_url": primary,
            })

        counts = {
            "scale": sum(1 for x in items if x["action"] == "Scale"),
            "refresh": sum(1 for x in items if x["action"] == "Refresh"),
            "merge": sum(1 for x in items if x["action"] == "Merge"),
            "prune": sum(1 for x in items if x["action"] == "Prune"),
        }
        return {"has_data": len(items) > 0, "items": items, "counts": counts}
    finally:
        conn.close()


def _read_env_file(ws: Path) -> dict[str, str]:
    env_path = ws / ".env"
    data: dict[str, str] = {}
    if not env_path.exists():
        return data
    for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        data[k.strip()] = v.strip().strip('"').strip("'")
    return data


def _write_env_vars(ws: Path, updates: dict[str, str]) -> None:
    env_path = ws / ".env"
    lines = env_path.read_text(encoding="utf-8", errors="ignore").splitlines() if env_path.exists() else []
    seen = set()
    new_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k = stripped.split("=", 1)[0].strip()
            if k in updates:
                new_lines.append(f'{k}="{updates[k]}"')
                seen.add(k)
                continue
        new_lines.append(line)
    for k, v in updates.items():
        if k not in seen and v:
            new_lines.append(f'{k}="{v}"')
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def _get_connections_status(ws: Path) -> dict[str, Any]:
    env = _read_env_file(ws)
    ga4_id = env.get("GA4_PROPERTY_ID") or os.environ.get("GA4_PROPERTY_ID", "")
    gsc_url = env.get("GSC_SITE_URL") or os.environ.get("GSC_SITE_URL", "")
    cred_path = env.get("GSC_CREDENTIALS_PATH") or env.get("GA4_CREDENTIALS_PATH") or ""
    return {
        "ga4_property_id": ga4_id,
        "gsc_site_url": gsc_url,
        "has_credentials": bool(cred_path and Path(cred_path).exists()),
        "credentials_path": cred_path,
    }


def _save_and_sync_connection(ws: Path, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    ga4_id = str(body.get("ga4_property_id", "")).strip()
    gsc_url = str(body.get("gsc_site_url", "")).strip()
    cred_json = str(body.get("credentials_json", "")).strip()
    source = str(body.get("source", "gsc")).strip().lower()

    updates: dict[str, str] = {}
    if ga4_id:
        updates["GA4_PROPERTY_ID"] = ga4_id
    if gsc_url:
        updates["GSC_SITE_URL"] = gsc_url

    if cred_json:
        try:
            json.loads(cred_json)
        except json.JSONDecodeError:
            return 400, {"error": "File JSON Service Account không hợp lệ."}
        secret_dir = ws / ".secrets"
        secret_dir.mkdir(parents=True, exist_ok=True)
        cred_file = secret_dir / "google_service_account.json"
        cred_file.write_text(cred_json, encoding="utf-8")
        cred_file.chmod(0o600)
        updates["GA4_CREDENTIALS_PATH"] = str(cred_file)
        updates["GSC_CREDENTIALS_PATH"] = str(cred_file)

    if updates:
        _write_env_vars(ws, updates)

    if not body.get("sync_now", True):
        return 200, {"ok": True, "message": "Đã lưu cấu hình kết nối."}

    if source not in ("ga4", "gsc"):
        return 400, {"error": "source phải là 'ga4' hoặc 'gsc'."}

    cmd_env = os.environ.copy()
    cmd_env.update(_read_env_file(ws))
    proc = subprocess.run(
        [sys.executable, "-m", "product_os.cli", "ingest", source],
        cwd=str(ws),
        env=cmd_env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        return 500, {
            "ok": False,
            "error": (proc.stderr or proc.stdout or "Đồng bộ thất bại").strip()[-500:],
        }
    return 200, {"ok": True, "message": f"Đã đồng bộ {source.upper()} thành công.", "output": proc.stdout[-500:]}


def _run_keyword_cluster(ws: Path, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """Phân cụm danh sách từ khóa (text hoặc CSV) bằng keyword_intelligence."""
    raw_text = str(body.get("keywords_text", "")).strip()
    if not raw_text:
        return 400, {"error": "Vui lòng nhập danh sách từ khóa hoặc nội dung CSV."}

    skill_scripts = KERNEL_ROOT / ".agents" / "skills" / "keyword-clustering-strategy" / "scripts"
    if str(skill_scripts) not in sys.path:
        sys.path.insert(0, str(skill_scripts))
    try:
        import keyword_intelligence as ki
    except Exception as exc:
        return 500, {"error": f"Không nạp được engine clustering: {exc}"}

    classifier = ki.MultiSignalIntentClassifier()
    clusters: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in raw_text.splitlines():
        line = line.strip()
        if not line or line.lower().startswith("keyword"):
            continue
        parts = [p.strip() for p in line.split(",")]
        kw = ki.clean_val(parts[0])
        if not kw:
            continue
        vol = int(ki.clean_val(parts[1])) if len(parts) > 1 and parts[1].isdigit() else 100
        intent = classifier.classify(kw)["intent"]
        opp = ki.calculate_opportunity_score(vol, 0.3, "Low", intent)
        quad = ki.classify_quadrant(vol, "Low", intent)
        clusters[intent].append({"keyword": kw, "volume": vol, "intent": intent, "opp_score": round(opp, 2), "quadrant": quad})

    result = [
        {"cluster": k, "count": len(v), "total_volume": sum(x["volume"] for x in v), "keywords": sorted(v, key=lambda x: x["opp_score"], reverse=True)[:50]}
        for k, v in clusters.items()
    ]
    return 200, {"clusters": sorted(result, key=lambda x: x["total_volume"], reverse=True)}


# ------------------------------------------------------------------ handler


# Map loại dữ liệu -> adapter CSV trong kernel packs. Mọi adapter nhận file CSV
# làm positional arg; một số pack SEO nhận thêm --date/--source.
CSV_INGEST_SCRIPTS = {
    "ga4": "packs/web-analytics/ingest_ga4_csv.py",
    "gsc": "packs/web-analytics/ingest_gsc_csv.py",
    "backlinks": "packs/seo-intelligence/ingest_backlinks_csv.py",
    "keywords": "packs/seo-intelligence/ingest_keywords_csv.py",
    "serp": "packs/seo-intelligence/ingest_serp_csv.py",
}

# Các loại hỗ trợ tham số --date/--source (pack seo-intelligence)
_CSV_INGEST_WITH_OPTS = {"backlinks", "keywords"}
_CSV_INGEST_WITH_DATE = {"backlinks", "keywords", "serp"}


def _ingest_csv(ws: Path, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """Nhận CSV text từ UI, lưu vào reports/imports/ rồi chạy adapter tương ứng."""
    itype = str(body.get("type") or "").strip().lower()
    csv_text = str(body.get("csv") or "")
    if itype not in CSV_INGEST_SCRIPTS:
        return 400, {"error": f"type phải là một trong: {', '.join(CSV_INGEST_SCRIPTS)}"}
    if not csv_text.strip():
        return 400, {"error": "Thiếu nội dung CSV (cột csv)."}
    if len(csv_text) > 5_000_000:
        return 400, {"error": "CSV vượt 5MB - hãy ingest qua CLI thay thế."}

    rel = CSV_INGEST_SCRIPTS[itype]
    # Workspace thật có packs/ symlink tới kernel; fallback kernel trực tiếp
    # cho workspace tối thiểu (dev/test) chưa scaffold packs.
    kernel_packs = Path(__file__).resolve().parent / "kernel"
    script = ws / rel
    if not script.is_file():
        script = kernel_packs / rel
    if not script.is_file():
        return 500, {"error": f"Thiếu adapter {rel}"}

    imports_dir = ws / "reports" / "imports"
    imports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = imports_dir / f"{itype}_{stamp}.csv"
    csv_path.write_text(csv_text, encoding="utf-8")

    args = [sys.executable, str(script), str(csv_path)]
    snap_date = str(body.get("date") or "").strip()
    if itype in _CSV_INGEST_WITH_DATE and snap_date:
        args += ["--date", snap_date]
    src_label = str(body.get("source") or "").strip()
    if itype in _CSV_INGEST_WITH_OPTS and src_label:
        args += ["--source", src_label]

    env = dict(os.environ)
    env["PRODUCT_OS_ROOT"] = str(ws)
    env["PRODUCT_OS_WORKSPACE"] = str(ws)
    try:
        proc = subprocess.run(args, cwd=ws, env=env,
                              capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return 504, {"error": "Ingest quá 120s - thử file nhỏ hơn."}
    out = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
    return (200 if proc.returncode == 0 else 500), {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "file": str(csv_path.relative_to(ws)),
        "output": out.strip()[-4000:],
    }


def _demo_seed(ws: Path) -> tuple[int, dict[str, Any]]:
    """Nạp dữ liệu mẫu (dataset_mode=sample) - CHỈ khi Data Mart đang trống.

    An toàn: từ chối khi đã có dữ liệu (sample hoặc real) để không ghi đè
    hoặc lật nhãn dataset_mode của dữ liệu thật.
    """
    conn = _connect_rw(ws)
    try:
        mode_row = conn.execute(
            "SELECT value FROM meta WHERE key='dataset_mode'").fetchone()
        mode = mode_row["value"] if mode_row else "empty"
        if mode != "empty":
            return 409, {"error": f"Data Mart đang ở chế độ '{mode}' - demo seed chỉ chạy khi trống. "
                                  "Dùng tab Data Connections hoặc form CSV để nạp dữ liệu thật."}
        n = conn.execute("SELECT COUNT(*) c FROM dim_features").fetchone()["c"]
        if n:
            return 409, {"error": "dim_features đã có dữ liệu - không seed demo."}
    except sqlite3.OperationalError:
        pass  # DB chưa init schema -> seed sẽ tạo
    finally:
        conn.close()

    # init_db.py --sample: idempotent, set dataset_mode='sample' (cấm kết luận KD)
    script = ws / "07_ANALYTICS" / "init_db.py"
    if not script.is_file():
        script = Path(__file__).resolve().parent / "kernel" / "07_ANALYTICS" / "init_db.py"
    if not script.is_file():
        return 500, {"error": "Thiếu init_db.py"}

    env = dict(os.environ)
    env["PRODUCT_OS_WORKSPACE"] = str(ws)
    env["PRODUCT_OS_ROOT"] = str(ws)
    try:
        proc = subprocess.run([sys.executable, str(script), "--sample"],
                              cwd=ws, env=env, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return 504, {"error": "Seed quá 120s."}
    out = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
    return (200 if proc.returncode == 0 else 500), {
        "ok": proc.returncode == 0,
        "output": out.strip()[-3000:],
        "dataset_mode": "sample",
    }


def make_handler(ws: Path, token: str):
    """Tạo RequestHandler gắn workspace `ws` + token auth."""

    class Handler(BaseHTTPRequestHandler):
        server_version = "ProductOS/1.0"

        def log_message(self, format: str, *args: Any) -> None:
            return

        # -- helpers -----------------------------------------------------

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, code: int, payload: Any) -> None:
            self._send(code, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")

        def _authorized(self) -> bool:
            return secrets.compare_digest(
                self.headers.get("X-ProductOS-Token", ""), token)

        def _client_key(self) -> str:
            return self.client_address[0] if self.client_address else "?"

        def _read_json(self) -> dict[str, Any]:
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype != "application/json":
                raise ValueError("Content-Type phải là application/json")
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0 or length > 1_000_000:
                raise ValueError("Body rỗng hoặc vượt 1MB")
            return json.loads(self.rfile.read(length).decode("utf-8"))

        # -- GET ---------------------------------------------------------

        def do_GET(self) -> None:
            # Error boundary: exception trong handler -> 500 JSON thay vì
            # drop connection (tránh UI trắng/treo không rõ nguyên nhân).
            try:
                self._do_GET()
            except (BrokenPipeError, ConnectionResetError):
                pass  # client ngắt kết nối - không phải lỗi server
            except Exception:
                traceback.print_exc()
                try:
                    self._send_json(500, {"error": "Lỗi hệ thống - xem log server."})
                except Exception:
                    pass

        def _do_GET(self) -> None:
            if _rate_limited(self._client_key(), "GET"):
                self._send_json(429, {"error": "Rate limit exceeded"})
                return
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)

            if parsed.path == "/":
                # Token bắt buộc ngay cả với trang HTML để tránh lộ token trong page source
                # cho ai reach được port (trên LAN khi --allow-remote).
                if not secrets.compare_digest((qs.get("token") or [""])[0], token):
                    self._send(401, b"Unauthorized - mo bang URL co ?token=", "text/plain; charset=utf-8")
                    return
                if not UI_HTML_PATH.is_file():
                    self._send_json(500, {"error": "Thiếu ui_app.html"})
                    return
                raw = UI_HTML_PATH.read_bytes().replace(
                    b"__PRODUCT_OS_TOKEN__", token.encode())
                self._send(200, raw, "text/html; charset=utf-8")
                return

            if not parsed.path.startswith("/api/"):
                self._send_json(404, {"error": "Not found"})
                return
            if not self._authorized():
                self._send_json(401, {"error": "Unauthorized - thiếu/sai X-ProductOS-Token"})
                return

            if parsed.path == "/api/overview":
                self._send_json(200, _get_overview(ws))
                return
            if parsed.path == "/api/opportunities":
                self._send_json(200, _get_opportunities(ws))
                return
            if parsed.path == "/api/data-health":
                self._send_json(200, _get_data_health(ws))
                return
            if parsed.path == "/api/action-queue":
                self._send_json(200, _get_action_queue(ws))
                return
            if parsed.path == "/api/prd":
                self._send_json(200, _get_prd(ws))
                return
            if parsed.path == "/api/experiments":
                self._send_json(200, _get_experiments(ws))
                return
            if parsed.path == "/api/decisions":
                self._send_json(200, _get_decisions(ws))
                return
            if parsed.path == "/api/content-lifecycle":
                self._send_json(200, _get_content_lifecycle(ws))
                return
            if parsed.path == "/api/seo-impact":
                conn = _connect_ro(ws)
                if conn is None:
                    self._send_json(200, {"error": "Chưa có Data Mart - chạy setup trước."})
                    return
                try:
                    from . import seo_impact
                    self._send_json(200, seo_impact.get_seo_impact(conn))
                finally:
                    conn.close()
                return
            if parsed.path == "/api/connections/status":
                self._send_json(200, _get_connections_status(ws))
                return
            if parsed.path == "/api/memory":
                q = (qs.get("q") or [""])[0]
                fk = (qs.get("feature_key") or [""])[0]
                inc = (qs.get("include_superseded") or ["0"])[0] in ("1", "true", "yes")
                conn = _connect_ro(ws)
                if conn is None:
                    self._send_json(200, {"query": q, "feature_key": fk,
                                          "seeds": [], "relations": [], "neighbors": []})
                    return
                try:
                    res = memory.recall_memory(
                        conn, query=q, feature_key=fk, include_superseded=inc, limit=12)
                finally:
                    conn.close()
                self._send_json(200, res)
                return

            self._send_json(404, {"error": "Not found"})

        # -- POST --------------------------------------------------------

        def do_POST(self) -> None:
            try:
                self._do_POST()
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception:
                traceback.print_exc()
                try:
                    self._send_json(500, {"error": "Lỗi hệ thống - xem log server."})
                except Exception:
                    pass

        def _do_POST(self) -> None:
            if _rate_limited(self._client_key(), "POST"):
                self._send_json(429, {"error": "Rate limit exceeded"})
                return
            parsed = urlparse(self.path)
            if not parsed.path.startswith("/api/"):
                self._send_json(404, {"error": "Not found"})
                return
            if not self._authorized():
                self._send_json(401, {"error": "Unauthorized - thiếu/sai X-ProductOS-Token"})
                return
            try:
                body = self._read_json()
            except Exception as e:
                self._send_json(400, {"error": f"JSON không hợp lệ: {e}"})
                return

            if parsed.path == "/api/insights":
                pain_point = str(body.get("pain_point", "")).strip()
                if not pain_point:
                    self._send_json(400, {"error": "Cần pain_point."})
                    return
                conn = _connect_rw(ws)
                try:
                    res = memory.log_insight(
                        conn,
                        pain_point=pain_point,
                        source=str(body.get("source", "interview")).strip() or "interview",
                        segment=str(body.get("segment", "")).strip(),
                        feature_key=str(body.get("feature_key", "")).strip(),
                        evidence_quote=str(body.get("evidence_quote", "")).strip(),
                        severity=int(body.get("severity", 3) or 3),
                    )
                finally:
                    conn.close()
                self._send_json(201, res)
                return

            if parsed.path == "/api/decisions":
                code, res = _create_decision(ws, body)
                self._send_json(code, res)
                return

            if parsed.path.startswith("/api/decisions/") and parsed.path.endswith("/close"):
                parts = parsed.path.strip("/").split("/")
                if len(parts) == 4 and parts[2].isdigit():
                    code, res = _close_decision(ws, int(parts[2]), body)
                    self._send_json(code, res)
                    return

            if parsed.path == "/api/action-queue":
                try:
                    idx = int(body.get("index", -1))
                except (TypeError, ValueError):
                    self._send_json(400, {"error": "Cần index (số thứ tự item)."})
                    return
                actor = self.client_address[0] if self.client_address else "ui"
                code, res = _update_action_queue_item(ws, idx, body, actor=actor)
                self._send_json(code, res)
                return

            if parsed.path == "/api/prd/brief":
                code, res = _prd_brief(ws, body)
                self._send_json(code, res)
                return

            if parsed.path == "/api/experiments":
                code, res = _create_experiment(ws, body)
                self._send_json(code, res)
                return

            if parsed.path == "/api/connections/sync":
                code, res = _save_and_sync_connection(ws, body)
                self._send_json(code, res)
                return

            if parsed.path == "/api/keyword-cluster":
                code, res = _run_keyword_cluster(ws, body)
                self._send_json(code, res)
                return

            if parsed.path == "/api/demo-seed":
                code, res = _demo_seed(ws)
                self._send_json(code, res)
                return

            if parsed.path == "/api/ingest/csv":
                code, res = _ingest_csv(ws, body)
                self._send_json(code, res)
                return

            # Alias cũ - giữ tương thích
            if parsed.path == "/api/seo-intelligence/ingest":
                code, res = _ingest_csv(ws, body)
                self._send_json(code, res)
                return

            if parsed.path.startswith("/api/experiments/"):
                parts = parsed.path.strip("/").split("/")
                if len(parts) == 3 and parts[2].isdigit():
                    code, res = _update_experiment(ws, int(parts[2]), body)
                    self._send_json(code, res)
                    return

            self._send_json(404, {"error": "Not found"})

    return Handler


def _is_loopback(host: str) -> bool:
    return host in LOOPBACK_HOSTS or host.startswith("127.")


def serve(ws: Path, host: str = "127.0.0.1", port: int = 8765,
          open_browser: bool = True, allow_remote: bool = False) -> int:
    """Khởi chạy Web UI cho workspace `ws`.

    host non-loopback bắt buộc allow_remote=True (token auth luôn bật).
    """
    if not _is_loopback(host) and not allow_remote:
        print(f"[!] Từ chối bind {host}: UI có mutation endpoints, không có auth "
              f"ngoài token. Nếu thật sự cần expose LAN, chạy lại với --allow-remote "
              f"(khuyến nghị đặt sau reverse proxy + TLS).")
        return 2

    token = secrets.token_urlsafe(24)
    server = ThreadingHTTPServer((host, port), make_handler(ws, token))
    url = f"http://{host}:{server.server_address[1]}/?token={token}"
    print(f"[+] Product OS UI đang chạy tại: {url}")
    print(f"    Workspace: {ws}")
    if not _is_loopback(host):
        print(f"    [!] Đang bind non-loopback ({host}) - token auth BẮT BUỘC, "
              f"không chia sẻ URL này cho người không tin cậy.")
    print("    Nhấn Ctrl+C để dừng.")
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] Đã dừng Product OS UI.")
    finally:
        server.server_close()
    return 0
