#!/usr/bin/env python3
"""Kênh phê duyệt của người thật ngoài MCP: list / approve / reject.

Agent chỉ tạo yêu cầu qua MCP agent_request_approval. Người vận hành duyệt ở
đây bằng CLI (ngoài tầm tay của model): resolved_by lấy từ --by, không tự khai.

Chạy:
    ./.venv/bin/python scripts/approvals.py list [--status PENDING]
    ./.venv/bin/python scripts/approvals.py approve <id> --by <tên người duyệt>
    ./.venv/bin/python scripts/approvals.py reject <id> --by <tên người duyệt> [--note "..."]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
ROOT = WS_ROOT
sys.path.insert(0, str(ROOT))
from _ws import repo_src_candidates
for _p in repo_src_candidates():
    sys.path.insert(0, str(_p))

from product_os.agent_runtime import list_approvals, resolve_approval  # noqa: E402
from product_os.workspace import find_workspace  # noqa: E402


def _db_path(ws: Path) -> Path:
    return ws / "07_ANALYTICS" / "data" / "analytics.sqlite"


def main() -> int:
    parser = argparse.ArgumentParser(description="Hàng đợi phê duyệt (kênh người thật)")
    parser.add_argument("--root", default="", help="Workspace root (mặc định tự tìm)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_list = sub.add_parser("list", help="Liệt kê approval theo trạng thái")
    p_list.add_argument("--status", default="PENDING", help="PENDING/APPROVED/REJECTED hoặc để trống = tất cả")
    p_appr = sub.add_parser("approve", help="Duyệt 1 approval")
    p_appr.add_argument("approval_id", type=int)
    p_appr.add_argument("--by", required=True, help="Tên người duyệt thật")
    p_appr.add_argument("--note", default="")
    p_rej = sub.add_parser("reject", help="Từ chối 1 approval")
    p_rej.add_argument("approval_id", type=int)
    p_rej.add_argument("--by", required=True, help="Tên người duyệt thật")
    p_rej.add_argument("--note", default="")
    args = parser.parse_args()

    ws = find_workspace(args.root)
    if not ws:
        print("[!] Không tìm thấy Product OS workspace. Set PRODUCT_OS_ROOT hoặc --root.")
        return 2
    db = _db_path(ws)
    if not db.is_file():
        print(f"[!] Chưa có data mart: {db}. Chạy product-os setup trước.")
        return 1

    if args.cmd == "list":
        rows = list_approvals(db, status=args.status.upper())
        if not rows:
            print(f"(không có approval trạng thái {args.status or 'tất cả'})")
            return 0
        for r in rows:
            print(f"#{r['approval_id']} [{r['status']}] {r['action']} "
                  f"run={r['run_id']} lúc={r['requested_at']}")
            if r["detail"]:
                print(f"    detail: {r['detail']}")
            if r["resolved_by"]:
                print(f"    resolved_by={r['resolved_by']} lúc={r['resolved_at']} note={r['note']}")
        return 0

    if args.cmd == "approve":
        res = resolve_approval(db, args.approval_id, approve=True,
                               resolved_by=args.by, note=args.note)
    else:
        res = resolve_approval(db, args.approval_id, approve=False,
                               resolved_by=args.by, note=args.note)
    print(res)
    return 0 if res.get("status") in ("APPROVED", "REJECTED") else 1


if __name__ == "__main__":
    sys.exit(main())
