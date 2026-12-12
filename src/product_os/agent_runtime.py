"""Agent Runtime - run ledger, tracing, resume, approval cho MCP agent.

Phase 3 nền tảng:
- agent_runs / agent_steps: mọi tool call của agent được ghi lại (tracing).
- resume: đọc lại run đang dở, biết step nào đã xong -> tiếp tục sau interruption.
- approval: hàng đợi phê duyệt cho action rủi ro (external_write).

Ledger nằm trong analytics.sqlite (cùng Data Mart) để một nguồn truy vết.
Tất cả hàm tự CREATE TABLE IF NOT EXISTS -> an toàn với DB cũ.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import yaml

# Phân tầng tool: read = chỉ đọc, write = ghi nội bộ, external = side-effect ra ngoài.
# Nguồn SSOT: 00_HARNESS_CORE/AGENT_MCP_TOOLS.yaml (check_contracts đối chiếu
# exact set với mcp_server.py). TOOL_TIERS dưới đây chỉ là fallback khi
# registry không đọc được.
TOOL_TIERS: dict[str, str] = {
    "log_decision": "write",
    "log_insight": "write",
    "log_jtbd": "write",
    "check_ads_action_guard": "external",
}
DEFAULT_TIER = "read"

_REGISTRY_PATH = (
    Path(__file__).resolve().parent / "kernel" / "00_HARNESS_CORE" / "AGENT_MCP_TOOLS.yaml"
)
_registry_cache: dict[str, dict] | None = None


def load_tool_registry() -> dict[str, dict]:
    """Đọc AGENT_MCP_TOOLS.yaml -> {tool_name: {tier, requires_approval}}.

    Cache trong process; lỗi đọc -> {} (caller fallback TOOL_TIERS).
    """
    global _registry_cache
    if _registry_cache is not None:
        return _registry_cache
    try:
        data = yaml.safe_load(_REGISTRY_PATH.read_text(encoding="utf-8")) or {}
        _registry_cache = {str(k): (v or {}) for k, v in (data.get("tools") or {}).items()}
    except (OSError, yaml.YAMLError):
        _registry_cache = {}
    return _registry_cache


def tool_tier(tool_name: str) -> str:
    entry = load_tool_registry().get(tool_name)
    if entry:
        return str(entry.get("tier") or DEFAULT_TIER)
    return TOOL_TIERS.get(tool_name, DEFAULT_TIER)


# Fail-closed fallback: khi registry không đọc được (file thiếu, YAML lỗi,
# instance chưa sync), vẫn chặn đúng các write tool đã biết nguy hiểm thay vì
# mở toang gate. check_contracts đảm bảo registry đầy đủ trong CI.
_APPROVAL_REQUIRED_FALLBACK = {"log_decision", "log_insight", "log_jtbd"}


def approval_required_tools() -> set[str]:
    registry = load_tool_registry()
    if not registry:
        return set(_APPROVAL_REQUIRED_FALLBACK)
    return {
        name for name, cfg in registry.items()
        if cfg.get("requires_approval")
    }

RUN_STATUSES = ("RUNNING", "DONE", "FAILED", "PAUSED")
STEP_STATUSES = ("DONE", "ERROR", "SKIPPED")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def ensure_ledger(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS agent_runs (
            run_id TEXT PRIMARY KEY,
            goal TEXT NOT NULL DEFAULT '',
            mode TEXT NOT NULL DEFAULT 'mcp_session',
            status TEXT NOT NULL DEFAULT 'RUNNING',
            plan_json TEXT NOT NULL DEFAULT '[]',
            started_at TEXT NOT NULL,
            finished_at TEXT,
            summary TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS agent_steps (
            step_id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            seq INTEGER NOT NULL,
            tool_name TEXT NOT NULL,
            tier TEXT NOT NULL DEFAULT 'read',
            args_summary TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'DONE',
            duration_ms INTEGER NOT NULL DEFAULT 0,
            error TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (run_id) REFERENCES agent_runs(run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_agent_steps_run ON agent_steps(run_id, seq);
        CREATE TABLE IF NOT EXISTS agent_approvals (
            approval_id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            action TEXT NOT NULL,
            detail_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'PENDING',
            requested_at TEXT NOT NULL,
            resolved_at TEXT,
            resolved_by TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT ''
        );
        """
    )
    conn.commit()


def _open(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    ensure_ledger(conn)
    return conn


def start_run(db_path: str | Path, goal: str = "", plan: list[str] | None = None,
              mode: str = "mcp_session") -> dict:
    """Mở 1 agent run mới. plan = danh sách bước dự kiến (để resume biết còn gì)."""
    run_id = uuid.uuid4().hex[:12]
    conn = _open(db_path)
    with conn:
        conn.execute(
            "INSERT INTO agent_runs (run_id, goal, mode, status, plan_json, started_at) "
            "VALUES (?,?,?,?,?,?)",
            (run_id, goal, mode, "RUNNING", json.dumps(plan or [], ensure_ascii=False), _now()),
        )
    conn.close()
    return {"run_id": run_id, "status": "RUNNING", "started_at": _now()}


def finish_run(db_path: str | Path, run_id: str, status: str = "DONE",
               summary: str = "") -> dict:
    """Đóng run. status: DONE | FAILED | PAUSED."""
    if status not in ("DONE", "FAILED", "PAUSED"):
        status = "DONE"
    conn = _open(db_path)
    with conn:
        conn.execute(
            "UPDATE agent_runs SET status=?, finished_at=?, summary=? WHERE run_id=?",
            (status, _now(), summary, run_id),
        )
    conn.close()
    return {"run_id": run_id, "status": status}


def _args_summary(args: tuple, kwargs: dict) -> str:
    """Tóm tắt args an toàn: chỉ ghi tên tham số + kiểu/độ dài, không ghi giá trị
    (tránh leak secret/token vào ledger)."""
    parts = []
    if args:
        parts.append(f"args[{len(args)}]")
    for k, v in kwargs.items():
        if isinstance(v, str):
            parts.append(f"{k}:str({len(v)})")
        elif isinstance(v, (list, tuple, dict)):
            parts.append(f"{k}:{type(v).__name__}({len(v)})")
        else:
            parts.append(f"{k}:{type(v).__name__}")
    return ",".join(parts)[:500]


def log_step(db_path: str | Path, run_id: str, tool_name: str,
             args: tuple = (), kwargs: dict | None = None,
             status: str = "DONE", duration_ms: int = 0,
             error: str = "") -> int:
    """Ghi 1 step vào run. Trả về step_id."""
    conn = _open(db_path)
    try:
        seq_row = conn.execute(
            "SELECT COALESCE(MAX(seq),0)+1 FROM agent_steps WHERE run_id=?", (run_id,)
        ).fetchone()
        seq = seq_row[0]
        tier = tool_tier(tool_name)
        with conn:
            cur = conn.execute(
                "INSERT INTO agent_steps (run_id, seq, tool_name, tier, args_summary, "
                "status, duration_ms, error, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (run_id, seq, tool_name, tier, _args_summary(args, kwargs or {}),
                 status, duration_ms, error[:500], _now()),
            )
        return cur.lastrowid
    finally:
        conn.close()


def traced_call(db_path: str | Path, run_id: str | None,
                fn: Callable) -> Callable:
    """Wrap 1 MCP tool fn: tự log step (DONE/ERROR + duration) vào ledger.

    run_id=None -> caller tự resolve run hiện tại (xem mcp_server._active_run_id).
    """
    def wrapper(*args, **kwargs):
        name = getattr(fn, "__name__", "unknown")
        rid = run_id or _ACTIVE_RUN_ID.get("id")
        if not rid:
            try:
                rid = ensure_session_run(db_path)
            except sqlite3.Error:
                return fn(*args, **kwargs)  # ledger lỗi -> không chặn tool
        t0 = time.monotonic()
        try:
            result = fn(*args, **kwargs)
            ms = int((time.monotonic() - t0) * 1000)
            err = ""
            status = "DONE"
            if isinstance(result, dict) and result.get("error"):
                status, err = "ERROR", str(result["error"])[:300]
            log_step(db_path, rid, name, args, kwargs, status, ms, err)
            return result
        except Exception as e:
            ms = int((time.monotonic() - t0) * 1000)
            try:
                log_step(db_path, rid, name, args, kwargs, "ERROR", ms, str(e))
            except sqlite3.Error:
                pass
            raise
    return wrapper


# Run hiện tại của MCP server process (1 process = 1 agent session).
_ACTIVE_RUN_ID: dict[str, str | None] = {"id": None}


def ensure_session_run(db_path: str | Path, goal: str = "mcp_session") -> str:
    """Lazy: tạo run 'mcp_session' nếu chưa có -> tracing luôn có chỗ ghi."""
    if not _ACTIVE_RUN_ID["id"]:
        res = start_run(db_path, goal=goal, mode="mcp_session")
        _ACTIVE_RUN_ID["id"] = res["run_id"]
    return _ACTIVE_RUN_ID["id"]  # type: ignore[return-value]


def get_run(db_path: str | Path, run_id: str = "") -> dict:
    """Trạng thái run + toàn bộ steps. run_id rỗng = run mới nhất."""
    conn = _open(db_path)
    conn.row_factory = sqlite3.Row
    if run_id:
        run = conn.execute("SELECT * FROM agent_runs WHERE run_id=?", (run_id,)).fetchone()
    else:
        run = conn.execute(
            "SELECT * FROM agent_runs ORDER BY started_at DESC LIMIT 1").fetchone()
    if not run:
        conn.close()
        return {"error": "Chưa có agent run nào."}
    steps = [dict(r) for r in conn.execute(
        "SELECT step_id, seq, tool_name, tier, args_summary, status, duration_ms, "
        "error, created_at FROM agent_steps WHERE run_id=? ORDER BY seq",
        (run["run_id"],)).fetchall()]
    approvals = [dict(r) for r in conn.execute(
        "SELECT approval_id, action, status, requested_at, resolved_at, resolved_by "
        "FROM agent_approvals WHERE run_id=? ORDER BY approval_id",
        (run["run_id"],)).fetchall()]
    out = dict(run)
    out["plan"] = json.loads(out.pop("plan_json") or "[]")
    out["steps"] = steps
    out["step_count"] = len(steps)
    out["approvals"] = approvals
    conn.close()
    return out


def resume_run(db_path: str | Path, run_id: str = "") -> dict:
    """Hỗ trợ resume sau interruption: trả về run + step đã xong + gợi ý bước kế.

    Agent đọc output này để biết tool nào đã chạy, step nào lỗi, còn plan nào chưa làm.
    """
    run = get_run(db_path, run_id)
    if "error" in run:
        return run
    done_tools = {s["tool_name"] for s in run["steps"] if s["status"] == "DONE"}
    failed = [s for s in run["steps"] if s["status"] == "ERROR"]
    pending_plan = [p for p in run.get("plan", [])
                    if not any(p.lower() in t.lower() or t.lower() in p.lower()
                               for t in done_tools)]
    return {
        "run_id": run["run_id"],
        "status": run["status"],
        "goal": run["goal"],
        "steps_done": len(done_tools),
        "steps_total": run["step_count"],
        "failed_steps": [{"seq": s["seq"], "tool": s["tool_name"], "error": s["error"]}
                         for s in failed],
        "completed_tools": sorted(done_tools),
        "pending_plan": pending_plan,
        "resume_hint": (
            "Run đang RUNNING/PAUSED - tiếp tục từ tool kế tiếp chưa gọi; "
            "nếu có failed_steps hãy đọc error trước khi retry."
            if run["status"] in ("RUNNING", "PAUSED")
            else f"Run đã {run['status']} - xem summary để quyết định mở run mới."
        ),
    }


def request_approval(db_path: str | Path, run_id: str, action: str,
                     detail: dict | None = None) -> dict:
    """Agent xin phê duyệt cho action rủi ro. Human duyệt qua agent_resolve_approval."""
    conn = _open(db_path)
    with conn:
        cur = conn.execute(
            "INSERT INTO agent_approvals (run_id, action, detail_json, requested_at) "
            "VALUES (?,?,?,?)",
            (run_id, action, json.dumps(detail or {}, ensure_ascii=False), _now()),
        )
        aid = cur.lastrowid
    conn.close()
    return {"approval_id": aid, "status": "PENDING", "action": action}


def list_approvals(db_path: str | Path, status: str = "") -> list[dict]:
    """Liệt kê approval (mặc định mọi trạng thái) - kênh người duyệt ngoài MCP dùng.

    Trả dict gồm approval_id, run_id, action, detail (da parse JSON),
    status, requested_at, resolved_at, resolved_by, note.
    """
    conn = _open(db_path)
    try:
        query = ("SELECT approval_id, run_id, action, detail_json, status, "
                 "requested_at, resolved_at, resolved_by, note FROM agent_approvals")
        params: tuple = ()
        if status:
            query += " WHERE status=?"
            params = (status.upper(),)
        query += " ORDER BY approval_id"
        rows = conn.execute(query, params).fetchall()
    finally:
        conn.close()
    out = []
    for r in rows:
        try:
            detail = json.loads(r[3] or "{}")
        except ValueError:
            detail = {}
        out.append({
            "approval_id": r[0], "run_id": r[1], "action": r[2],
            "detail": detail, "status": r[4], "requested_at": r[5],
            "resolved_at": r[6], "resolved_by": r[7], "note": r[8],
        })
    return out


def resolve_approval(db_path: str | Path, approval_id: int, approve: bool,
                     resolved_by: str = "user", note: str = "") -> dict:
    """Human approve/reject 1 approval request."""
    conn = _open(db_path)
    with conn:
        cur = conn.execute(
            "UPDATE agent_approvals SET status=?, resolved_at=?, resolved_by=?, note=? "
            "WHERE approval_id=? AND status='PENDING'",
            ("APPROVED" if approve else "REJECTED", _now(), resolved_by, note,
             approval_id),
        )
        found = cur.rowcount > 0
    conn.close()
    return {"approval_id": approval_id,
            "status": "APPROVED" if approve else "REJECTED" if found else "NOT_FOUND"}


def _normalized_call(func: Callable | None, args: tuple, kwargs: dict) -> dict | None:
    """Bind args/kwargs theo signature thật -> positional và kwargs tương
    đương cho cùng fingerprint. None nếu không bind được (dùng raw fallback).
    """
    if func is None:
        return None
    try:
        import inspect
        bound = inspect.signature(func).bind(*args, **kwargs)
        bound.apply_defaults()
        return {k: str(v) for k, v in bound.arguments.items()}
    except (TypeError, ValueError):
        return None


def args_fingerprint(args: tuple, kwargs: dict, func: Callable | None = None) -> str:
    """Fingerprint ổn định của 1 tool call - dùng để approval gắn đúng args,
    tránh duyệt 'log_decision' rồi replay với nội dung khác.

    Khi có func: chuẩn hóa qua signature.bind (positional == kwargs).
    Khi không: fingerprint trên args/kwargs thô (tương thích cũ).
    """
    normalized = _normalized_call(func, args, kwargs)
    if normalized is not None:
        raw = json.dumps(normalized, ensure_ascii=False, sort_keys=True)
    else:
        payload = {
            "args": [str(a) for a in args],
            "kwargs": {k: str(v) for k, v in sorted(kwargs.items())},
        }
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _approval_detail_fingerprint(detail_json: str) -> str:
    try:
        detail = json.loads(detail_json or "{}")
    except ValueError:
        return ""
    if isinstance(detail, dict):
        return str(detail.get("fingerprint") or "")
    return ""


def write_approval_granted(db_path: str | Path | None, tool_name: str,
                           args: tuple, kwargs: dict,
                           func: Callable | None = None) -> bool:
    """True nếu tồn tại approval APPROVED cho đúng tool + đúng fingerprint args.

    Approval row được tạo qua agent_request_approval với
    detail={"fingerprint": <fp>} rồi approve qua agent_resolve_approval.
    db_path=None (chưa có data mart) -> fail-closed: trả False cho tool
    thuộc diện gated.
    """
    if tool_name not in approval_required_tools():
        return True
    if db_path is None:
        return False
    fp = args_fingerprint(args, kwargs, func=func)
    conn = _open(db_path)
    try:
        rows = conn.execute(
            "SELECT detail_json FROM agent_approvals "
            "WHERE action=? AND status='APPROVED'",
            (tool_name,),
        ).fetchall()
    finally:
        conn.close()
    return any(_approval_detail_fingerprint(r[0]) == fp for r in rows)


def gated_write_check(db_path: str | Path | None, tool_name: str,
                      args: tuple, kwargs: dict,
                      func: Callable | None = None) -> dict | None:
    """Cổng phê duyệt cho MCP write tool - fail-closed.

    Trả None nếu tool không cần approval hoặc đã được approve đúng args.
    Ngược lại trả denial payload kèm approval_request sẵn sàng để agent
    forward sang agent_request_approval rồi retry cùng tham số.
    db_path=None -> vẫn deny (không verify được approval khi thiếu data mart).
    """
    if write_approval_granted(db_path, tool_name, args, kwargs, func=func):
        return None
    reason = (
        "chưa có data mart để verify approval (chạy product-os setup)"
        if db_path is None
        else "cần human approval trước khi ghi"
    )
    return {
        "error": (
            f"{tool_name} là write tool: {reason}. "
            "Gọi agent_request_approval với approval_request bên dưới, chờ "
            "approve qua agent_resolve_approval, rồi gọi lại tool với đúng "
            "tham số này."
        ),
        "requires_approval": True,
        "tool": tool_name,
        "approval_request": {
            "action": tool_name,
            "detail": {
                "fingerprint": args_fingerprint(args, kwargs, func=func),
                "args_summary": _args_summary(args, kwargs),
            },
        },
    }
