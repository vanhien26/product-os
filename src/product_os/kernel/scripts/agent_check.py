#!/usr/bin/env python3
"""Agent preflight - kiểm tra các cổng trước khi phân tích hoặc gọi LLM.

Chạy:
    ./.venv/bin/python scripts/agent_check.py
    ./.venv/bin/python scripts/agent_check.py --json
    ./.venv/bin/python scripts/agent_check.py --report   # luôn exit 0, dùng cho verify

Exit code:
    0  ready=true (hoặc --report)
    1  có gate chặn phân tích
    2  không tìm thấy workspace
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
ROOT = WS_ROOT
sys.path.insert(0, str(ROOT))
from _ws import repo_src_candidates
for _p in repo_src_candidates():
    sys.path.insert(0, str(_p))

from product_os.preflight import build_preflight  # noqa: E402
from product_os.workspace import find_workspace  # noqa: E402


def _yes(value: bool) -> str:
    return "yes" if value else "no"


def _audit_stale_override(ws: Path, result: dict, enabled: bool) -> None:
    """Ghi audit khi --allow-stale thực sự override một dataset cũ.

    Gate giữ read-only; việc ghi audit nằm ở tầng script. Mỗi dòng JSONL gồm
    timestamp, workspace, tuổi dữ liệu - đủ để truy vết ai đã phân tích trên
    dữ liệu stale.
    """
    if not enabled:
        return
    dataset = next((g for g in result.get("gates", []) if g["name"] == "dataset"), {})
    details = dataset.get("details") or {}
    if not details.get("stale_override"):
        return
    try:
        audit_dir = ws / "reports"
        audit_dir.mkdir(parents=True, exist_ok=True)
        record = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": "preflight_stale_override",
            "workspace": str(ws),
            "dataset_mode": details.get("dataset_mode"),
            "age_days": details.get("age_days"),
            "last_ingest_at": details.get("last_ingest_at"),
        }
        with (audit_dir / "agent_preflight_audit.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass  # audit là best-effort, không được làm hỏng preflight


def render(result: dict) -> str:
    lines = [
        f"AGENT PREFLIGHT: {'READY' if result['ready'] else 'NOT READY'}",
        f"workspace: {result['workspace']}",
        (
            f"analysis_allowed={_yes(result['analysis_allowed'])} | "
            f"llm_allowed={_yes(result['llm_allowed'])} | "
            f"mcp_ready={_yes(result['mcp_ready'])}"
        ),
        "",
    ]
    for gate in result["gates"]:
        lines.append(f"[{gate['status'].upper():4}] {gate['name']}: {gate['message']}")
    if result["blocking_reasons"]:
        lines += ["", "Chặn phân tích:"]
        lines += [f"  - {reason}" for reason in result["blocking_reasons"]]
    if result["warnings"]:
        lines += ["", "Cảnh báo:"]
        lines += [f"  - {reason}" for reason in result["warnings"]]
    if result["next_actions"]:
        lines += ["", "Việc tiếp theo:"]
        lines += [f"  {index}. {action}" for index, action in enumerate(result["next_actions"], 1)]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Preflight các cổng agent")
    parser.add_argument("--root", default="", help="Workspace root")
    parser.add_argument("--json", action="store_true", help="Chỉ in JSON")
    parser.add_argument("--report", action="store_true", help="Luôn exit 0, dùng cho verify")
    parser.add_argument("--strict", action="store_true", help="Exit 1 nếu có bất kỳ gate warn/fail")
    parser.add_argument("--allow-stale", action="store_true",
                        help="Cho phép phân tích trên dataset >7 ngày (ghi audit log)")
    args = parser.parse_args()

    ws = find_workspace(args.root)
    if not ws:
        print("[!] Không tìm thấy Product OS workspace. Set PRODUCT_OS_ROOT hoặc --root.")
        return 2

    result = build_preflight(ws, allow_stale=args.allow_stale)
    # Audit kích hoạt khi override thực sự bật, kể cả qua env PRODUCT_OS_ALLOW_STALE
    _audit_stale_override(ws, result, enabled=bool(result.get("allow_stale")))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render(result))

    if args.report:
        return 0
    if args.strict:
        return 0 if all(gate["status"] == "pass" for gate in result["gates"]) else 1
    return 0 if result["ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
