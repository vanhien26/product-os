"""Mặt phẳng thực thi thay đổi ads có kiểm soát: propose -> preview -> approve -> apply -> rollback.

Nguyên tắc:
- Tạo đề xuất (PROPOSED) không ghi ra ngoài.
- Apply bắt buộc có approval APPROVED gắn change_set_id trong agent_approvals.
- Mặc định dry-run: ghi kết quả mô phỏng, không chạm tài khoản thật.
- Live apply fail-closed: thiếu credential của nền tảng thì từ chối, giữ nguyên PROPOSED.
  Adapter live chỉ chạy khi đủ env credential; trong môi trường chưa kiểm chứng
  với tài khoản thật nó trả lỗi rõ ràng thay vì ghi bừa.
- Tăng/giảm ngân sách quá 20% bị chặn theo AGENT_SAFETY_CONTRACT.yaml.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PLATFORMS = {"google_ads", "meta_ads"}
ACTIONS = {"update_budget", "pause_campaign", "activate_campaign", "update_bid", "rename"}
MAX_BUDGET_CHANGE_PCT = 20.0

_SCHEMA = """
CREATE TABLE IF NOT EXISTS change_sets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    action TEXT NOT NULL,
    target_id TEXT NOT NULL,
    params_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'PROPOSED',
    dry_run INTEGER NOT NULL DEFAULT 1,
    rollback_of INTEGER,
    created_at TEXT NOT NULL,
    applied_at TEXT,
    applied_by TEXT NOT NULL DEFAULT '',
    result_json TEXT NOT NULL DEFAULT '{}'
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _open(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    out = dict(row)
    try:
        out["params"] = json.loads(out.pop("params_json") or "{}")
    except ValueError:
        out["params"] = {}
    try:
        out["result"] = json.loads(out.pop("result_json") or "{}")
    except ValueError:
        out["result"] = {}
    out["dry_run"] = bool(out["dry_run"])
    return out


def _budget_change_blocked(action: str, params: dict[str, Any]) -> str:
    if action != "update_budget":
        return ""
    before = (params.get("before") or {}).get("budget")
    after = (params.get("after") or {}).get("budget")
    try:
        before_f, after_f = float(before), float(after)
    except (TypeError, ValueError):
        return ""
    if before_f <= 0:
        return ""
    pct = abs(after_f - before_f) / before_f * 100
    if pct > MAX_BUDGET_CHANGE_PCT:
        return (f"Thay đổi ngân sách {pct:.1f}% vượt trần {MAX_BUDGET_CHANGE_PCT}% "
                "theo safety contract; chia nhỏ thay đổi hoặc xin duyệt ngoại lệ ngoài hệ thống")
    return ""


def create_change_set(db_path: str | Path, platform: str, action: str,
                      target_id: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Tạo đề xuất thay đổi (chưa áp dụng). params dùng quy ước before/after."""
    if platform not in PLATFORMS:
        raise ValueError(f"platform không hợp lệ: {platform} (chọn: {sorted(PLATFORMS)})")
    if action not in ACTIONS:
        raise ValueError(f"action không hợp lệ: {action} (chọn: {sorted(ACTIONS)})")
    params = params or {}
    blocked = _budget_change_blocked(action, params)
    if blocked:
        raise ValueError(blocked)
    conn = _open(db_path)
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO change_sets (platform, action, target_id, params_json, created_at) "
                "VALUES (?,?,?,?,?)",
                (platform, action, target_id, json.dumps(params, ensure_ascii=False), _now()),
            )
        row = conn.execute("SELECT * FROM change_sets WHERE id=?", (cur.lastrowid,)).fetchone()
    finally:
        conn.close()
    return _row_to_dict(row)


def get_change_set(db_path: str | Path, change_set_id: int) -> dict[str, Any] | None:
    conn = _open(db_path)
    try:
        row = conn.execute("SELECT * FROM change_sets WHERE id=?", (change_set_id,)).fetchone()
    finally:
        conn.close()
    return _row_to_dict(row) if row else None


def list_change_sets(db_path: str | Path, status: str = "") -> list[dict[str, Any]]:
    conn = _open(db_path)
    try:
        if status:
            rows = conn.execute(
                "SELECT * FROM change_sets WHERE status=? ORDER BY id", (status.upper(),)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM change_sets ORDER BY id").fetchall()
    finally:
        conn.close()
    return [_row_to_dict(r) for r in rows]


def preview_change_set(db_path: str | Path, change_set_id: int) -> dict[str, Any]:
    """Xem trước thay đổi theo từng trường before -> after, không áp dụng."""
    cs = get_change_set(db_path, change_set_id)
    if cs is None:
        raise ValueError(f"Không thấy change_set #{change_set_id}")
    before = cs["params"].get("before") or {}
    after = cs["params"].get("after") or {}
    fields = []
    for key in sorted(set(before) | set(after)):
        fields.append({"field": key, "before": before.get(key), "after": after.get(key)})
    return {
        "id": cs["id"], "platform": cs["platform"], "action": cs["action"],
        "target_id": cs["target_id"], "status": cs["status"],
        "fields": fields,
        "other_params": {k: v for k, v in cs["params"].items() if k not in ("before", "after")},
    }


def _approved_for(db_path: str | Path, change_set_id: int) -> bool:
    """True nếu có approval APPROVED với detail.change_set_id khớp."""
    conn = _open(db_path)
    try:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_approvals'"
        ).fetchone()
        if not exists:
            return False
        rows = conn.execute(
            "SELECT detail_json FROM agent_approvals WHERE status='APPROVED'"
        ).fetchall()
    finally:
        conn.close()
    for (detail_json,) in rows:
        try:
            detail = json.loads(detail_json or "{}")
        except ValueError:
            continue
        if isinstance(detail, dict) and detail.get("change_set_id") == change_set_id:
            return True
    return False


def _live_credentials_missing(platform: str) -> list[str]:
    required = {
        "google_ads": ["GOOGLE_ADS_CUSTOMER_ID", "GOOGLE_ADS_LOGIN_CUSTOMER_ID",
                       "GOOGLE_ADS_DEVELOPER_TOKEN"],
        "meta_ads": ["META_ACCESS_TOKEN"],
    }[platform]
    return [k for k in required if not os.environ.get(k)]


def apply_change_set(db_path: str | Path, change_set_id: int,
                     approved_by: str = "", live: bool = False) -> dict[str, Any]:
    """Áp dụng change set đã có approval gắn change_set_id.

    live=False (mặc định): dry-run, ghi kết quả mô phỏng.
    live=True: fail-closed khi thiếu credential; đủ credential vẫn trả lỗi
    'chưa kiểm chứng với tài khoản thật' cho tới khi adapter live được nghiệm thu.
    """
    cs = get_change_set(db_path, change_set_id)
    if cs is None:
        raise ValueError(f"Không thấy change_set #{change_set_id}")
    if cs["status"] != "PROPOSED":
        raise ValueError(f"change_set #{change_set_id} đang ở trạng thái {cs['status']}, không áp dụng lại được")
    if not _approved_for(db_path, change_set_id):
        raise ValueError(
            f"Thiếu approval APPROVED gắn change_set_id={change_set_id}. "
            "Tạo approval qua agent_request_approval (detail chứa change_set_id), "
            "người thật duyệt qua product-os approvals, rồi mới apply."
        )
    result: dict[str, Any]
    if live:
        missing = _live_credentials_missing(cs["platform"])
        if missing:
            raise ValueError(f"Live apply bị chặn: thiếu credential {missing} cho {cs['platform']}")
        raise ValueError(
            "Live adapter chưa được nghiệm thu với tài khoản thật trong môi trường này; "
            "giữ ở dry-run cho tới khi chạy kiểm chứng trên tài khoản sandbox."
        )
    result = {"dry_run": True, "simulated": True,
              "platform": cs["platform"], "action": cs["action"], "target_id": cs["target_id"]}
    conn = _open(db_path)
    try:
        with conn:
            conn.execute(
                "UPDATE change_sets SET status='APPLIED', dry_run=1, applied_at=?, "
                "applied_by=?, result_json=? WHERE id=?",
                (_now(), approved_by, json.dumps(result, ensure_ascii=False), change_set_id),
            )
        updated = get_change_set(db_path, change_set_id)
    finally:
        conn.close()
    assert updated is not None
    if updated.get("rollback_of"):
        mark_rolled_back(db_path, change_set_id)
    return updated


def rollback_change_set(db_path: str | Path, change_set_id: int) -> dict[str, Any]:
    """Tạo change set đảo ngược (before/after hoán đổi) cho một change set đã APPLIED.

    Việc áp dụng bản đảo ngược vẫn cần approval riêng gắn change_set_id mới.
    Khi bản đảo ngược được áp dụng, bản gốc chuyển sang ROLLED_BACK.
    """
    cs = get_change_set(db_path, change_set_id)
    if cs is None:
        raise ValueError(f"Không thấy change_set #{change_set_id}")
    if cs["status"] != "APPLIED":
        raise ValueError(f"change_set #{change_set_id} chưa APPLIED, không rollback được")
    params = dict(cs["params"])
    params["before"] = cs["params"].get("after") or {}
    params["after"] = cs["params"].get("before") or {}
    conn = _open(db_path)
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO change_sets (platform, action, target_id, params_json, "
                "created_at, rollback_of) VALUES (?,?,?,?,?,?)",
                (cs["platform"], cs["action"], cs["target_id"],
                 json.dumps(params, ensure_ascii=False), _now(), change_set_id),
            )
        row = conn.execute("SELECT * FROM change_sets WHERE id=?", (cur.lastrowid,)).fetchone()
    finally:
        conn.close()
    return _row_to_dict(row)


def mark_rolled_back(db_path: str | Path, change_set_id: int) -> None:
    """Đánh dấu bản gốc đã được rollback sau khi bản đảo ngược áp dụng thành công."""
    cs = get_change_set(db_path, change_set_id)
    if cs is None or not cs.get("rollback_of"):
        return
    original_id = int(cs["rollback_of"])
    conn = _open(db_path)
    try:
        with conn:
            conn.execute(
                "UPDATE change_sets SET status='ROLLED_BACK' WHERE id=? AND status='APPLIED'",
                (original_id,),
            )
    finally:
        conn.close()
