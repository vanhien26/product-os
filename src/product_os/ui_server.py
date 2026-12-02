"""Local Web UI server cho Product OS (`product-os ui`).

Chạy hoàn toàn bằng Python stdlib (ThreadingHTTPServer + sqlite3),
không cần Node.js hay build frontend riêng.
"""

from __future__ import annotations

import json
import sqlite3
import webbrowser
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from . import memory
from .workspace import collect_session_context

UI_HTML_PATH = Path(__file__).resolve().parent / "ui_app.html"


def _db_path(ws: Path) -> Path:
    return ws / "07_ANALYTICS" / "data" / "analytics.sqlite"


def _connect_rw(ws: Path) -> sqlite3.Connection:
    db = _db_path(ws)
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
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


def _get_overview(ws: Path) -> dict[str, Any]:
    ctx = collect_session_context(ws)
    features: list[dict[str, Any]] = []
    insights: list[dict[str, Any]] = []
    decisions: list[dict[str, Any]] = []

    conn = _connect_ro(ws)
    if conn is not None:
        try:
            if _table_exists(conn, "dim_features"):
                features = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT feature_id, feature_name, status FROM dim_features ORDER BY feature_id"
                    ).fetchall()
                ]
            if _table_exists(conn, "customer_insights"):
                insights = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT * FROM customer_insights ORDER BY id DESC LIMIT 50"
                    ).fetchall()
                ]
            if _table_exists(conn, "decision_audit_trail"):
                decisions = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT * FROM decision_audit_trail ORDER BY id DESC LIMIT 50"
                    ).fetchall()
                ]
        finally:
            conn.close()

    return {
        "context": ctx,
        "features": features,
        "insights": insights,
        "decisions": decisions,
    }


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


def make_handler(ws: Path):
    """Tạo RequestHandler gắn với Product OS workspace `ws`."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, payload: Any) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            data = self.rfile.read(length)
            return json.loads(data.decode("utf-8"))

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/":
                if not UI_HTML_PATH.is_file():
                    self._send_json(500, {"error": "Thiếu ui_app.html"})
                    return
                raw = UI_HTML_PATH.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if parsed.path == "/api/overview":
                self._send_json(200, _get_overview(ws))
                return

            if parsed.path == "/api/memory":
                qs = parse_qs(parsed.query)
                q = (qs.get("q") or [""])[0]
                fk = (qs.get("feature_key") or [""])[0]
                inc = (qs.get("include_superseded") or ["0"])[0] in ("1", "true", "yes")
                conn = _connect_ro(ws)
                if conn is None:
                    self._send_json(200, {"query": q, "feature_key": fk, "seeds": [], "relations": [], "neighbors": []})
                    return
                try:
                    res = memory.recall_memory(
                        conn, query=q, feature_key=fk, include_superseded=inc, limit=12
                    )
                finally:
                    conn.close()
                self._send_json(200, res)
                return

            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            try:
                body = self._read_json()
            except Exception:
                self._send_json(400, {"error": "JSON không hợp lệ."})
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

            self._send_json(404, {"error": "Not found"})

    return Handler


def serve(ws: Path, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> int:
    """Khởi chạy Local Web UI cho workspace `ws`."""
    server = ThreadingHTTPServer((host, port), make_handler(ws))
    url = f"http://{host}:{server.server_address[1]}"
    print(f"[+] Product OS UI đang chạy tại: {url}")
    print(f"    Workspace: {ws}")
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
