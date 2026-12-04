#!/usr/bin/env python3
"""
MCP Action Guard - Chốt chặn an toàn cho mọi hành động mutating qua MCP (Meta Ads, Backend...).

Mục tiêu:
  - Mặc định access_mode='read_only': chặn toàn bộ thao tác ghi/chi tiền.
  - Khi bật 'read_write_paused':
      1. Tạo mới campaign/adset/ad bắt buộc status='PAUSED'.
      2. Thay đổi budget vượt max_budget_change_pct_per_edit (20%) bị chặn.
      3. Mọi thao tác mutating bắt buộc approved_by_user=True (không tự ý chạy ngầm).
      4. Kiểm tra cooldown_hours_between_edits (48h) trên cùng target_id để bảo vệ Learning Phase.
  - Ghi log mọi kiểm tra vào 07_ANALYTICS/data/mcp_audit.jsonl.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import yaml

READ_ONLY_ACTIONS = {"read_insights", "list_campaigns", "list_adsets", "get_ad_account", "check_pixel"}
MUTATING_ADS_ACTIONS = {
    "create_campaign",
    "create_adset",
    "create_ad",
    "update_budget",
    "update_targeting",
    "pause_campaign",
    "activate_campaign",
}


def _load_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _recent_edit_exists(audit_log: Path, target_id: str, cooldown_hours: int) -> bool:
    if not target_id or cooldown_hours <= 0 or not audit_log.is_file():
        return False
    cutoff = datetime.now(timezone.utc) - timedelta(hours=cooldown_hours)
    try:
        for line in audit_log.read_text(encoding="utf-8").splitlines()[-200:]:
            if not line.strip():
                continue
            entry = json.loads(line)
            if (
                entry.get("allowed") is True
                and entry.get("target_id") == target_id
                and entry.get("action") in ("update_budget", "update_targeting")
            ):
                ts = datetime.fromisoformat(entry["timestamp"])
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if ts >= cutoff:
                    return True
    except (OSError, ValueError, KeyError):
        return False
    return False


def _append_audit(audit_log: Path, record: dict) -> None:
    try:
        audit_log.parent.mkdir(parents=True, exist_ok=True)
        with audit_log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


def check_ads_action(
    ws: Path,
    action: str,
    target_id: str = "",
    budget_change_pct: Optional[float] = None,
    target_status: str = "PAUSED",
    approved_by_user: bool = False,
    platform: str = "meta_ads",
    landing_url: str = "",
) -> dict:
    """Kiểm tra policy an toàn trước khi thực thi một hành động Ads qua MCP.

    platform: 'meta_ads' | 'google_ads' (hoặc tên key trong data_sources).
    Guardrails đọc từ packs/<platform>/benchmarks.yaml (meta-ads, google-ads).
    """
    pack_dir = platform.replace("_", "-")
    cfg = _load_yaml(ws / "config.yaml")
    bench = _load_yaml(ws / "packs" / pack_dir / "benchmarks.yaml")
    ma = (cfg.get("data_sources") or {}).get(platform) or {}
    delivery = bench.get("delivery_guardrails") or {}

    access_mode = str(ma.get("access_mode") or "read_only").strip()
    if "{{" in access_mode:
        access_mode = "read_only"

    max_pct = float(delivery.get("max_budget_change_pct_per_edit") or 20)
    cooldown_h = int(delivery.get("cooldown_hours_between_edits") or 48)
    audit_log = ws / "07_ANALYTICS" / "data" / "mcp_audit.jsonl"

    def _finish(allowed: bool, reason: str) -> dict:
        res = {
            "allowed": allowed,
            "action": action,
            "target_id": target_id,
            "platform": platform,
            "access_mode": access_mode,
            "reason": reason,
        }
        _append_audit(audit_log, {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **res,
            "budget_change_pct": budget_change_pct,
            "target_status": target_status,
            "approved_by_user": approved_by_user,
        })
        return res

    if action in READ_ONLY_ACTIONS:
        return _finish(True, "Hành động chỉ đọc, được phép.")

    if action not in MUTATING_ADS_ACTIONS:
        return _finish(False, f"Hành động '{action}' chưa nằm trong danh sách cho phép của guard.")

    if access_mode == "read_only":
        return _finish(
            False,
            "Chế độ hiện tại là read_only. Chặn mọi thao tác thay đổi trên tài khoản Ads.",
        )

    if action in ("create_campaign", "create_adset", "create_ad"):
        if str(target_status).upper() != "PAUSED":
            return _finish(
                False,
                "Bắt buộc tạo mới ở trạng thái PAUSED để con người kiểm tra trước khi chạy tiền thật.",
            )

    if action == "update_budget" and budget_change_pct is not None:
        if abs(float(budget_change_pct)) > max_pct:
            return _finish(
                False,
                f"Thay đổi ngân sách {budget_change_pct}% vượt ngưỡng an toàn {max_pct}% mỗi lần sửa (tránh reset Learning Phase).",
            )

    if action in ("update_budget", "update_targeting") and _recent_edit_exists(audit_log, target_id, cooldown_h):
        return _finish(
            False,
            f"Target '{target_id}' vừa được chỉnh sửa trong {cooldown_h}h gần nhất (cooldown bảo vệ Learning Phase).",
        )

    lp_warning = ""
    if landing_url and action in ("create_campaign", "create_adset", "create_ad", "update_budget", "activate_campaign"):
        try:
            from product_os.ads_seo import inspect_landing_page
        except ImportError:
            import sys as _sys
            _src = str(Path(__file__).resolve().parents[3])
            if _src not in _sys.path:
                _sys.path.insert(0, _src)
            from product_os.ads_seo import inspect_landing_page
        lp = inspect_landing_page(ws, landing_url)
        if lp["status"] == "UNHEALTHY":
            issues_str = ", ".join(
                [str(i.get("code") or "issue") for i in lp["scan_issues"]]
                + [f"CWV_POOR:{m}" for m in lp["poor_cwv"]]
            )
            return _finish(
                False,
                f"LANDING_PAGE_UNHEALTHY ({landing_url}): {issues_str}. Cần sửa trang đích trước khi chi thêm tiền Ads.",
            )
        if lp["status"] == "UNKNOWN":
            reasons_str = "; ".join(lp.get("reasons") or ["thiếu dữ liệu kiểm tra"])
            if delivery.get("allow_unverified_lp"):
                # Escape hatch có chủ đích: user opt-in chấp nhận LP chưa verify.
                # Vẫn bắt buộc approved_by_user + PAUSED; UNHEALTHY không bao giờ qua.
                lp_warning = (
                    f"LP_UNVERIFIED ({landing_url}): {reasons_str}. "
                    "User đã opt-in allow_unverified_lp - chạy scan_web + check_cwv "
                    "cho URL này trước khi activate campaign."
                )
            else:
                return _finish(
                    False,
                    f"LANDING_PAGE_UNKNOWN ({landing_url}): {reasons_str}. "
                    "Chưa đủ bằng chứng trang đích khỏe - chạy scan_web + check_cwv "
                    "cho URL này, bật delivery_guardrails.allow_unverified_lp trong "
                    "benchmarks.yaml, hoặc yêu cầu approval đặc biệt trước khi chi tiền Ads.",
                )

    if not approved_by_user:
        return _finish(
            False,
            "Thiếu xác nhận tường minh của người dùng (approved_by_user=True). Chỉ xuất bản nháp dry-run để duyệt.",
        )

    reason = "Đạt toàn bộ điều kiện an toàn và đã có xác nhận người dùng."
    if lp_warning:
        reason += f" CẢNH BÁO: {lp_warning}"
    return _finish(True, reason)
