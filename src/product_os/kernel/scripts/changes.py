#!/usr/bin/env python3
"""Mặt phẳng thực thi thay đổi ads cho người thật: propose/list/preview/apply/rollback.

Luồng chuẩn: agent (hoặc người) tạo đề xuất -> preview -> xin duyệt và người thật
approve qua `product-os approvals` -> apply ở chế độ dry-run mặc định.
Live apply fail-closed khi thiếu credential của nền tảng.

Chạy:
    ./.venv/bin/python scripts/changes.py propose --platform meta_ads --action update_budget --target <id> --params '{"before":{"budget":100},"after":{"budget":110}}'
    ./.venv/bin/python scripts/changes.py list [--status PROPOSED]
    ./.venv/bin/python scripts/changes.py preview <id>
    ./.venv/bin/python scripts/changes.py apply <id> --by <tên người duyệt> [--live]
    ./.venv/bin/python scripts/changes.py rollback <id>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
ROOT = WS_ROOT
sys.path.insert(0, str(ROOT))
from _ws import repo_src_candidates
for _p in repo_src_candidates():
    sys.path.insert(0, str(_p))

from product_os.change_sets import (  # noqa: E402
    apply_change_set,
    create_change_set,
    list_change_sets,
    preview_change_set,
    rollback_change_set,
)
from product_os.workspace import find_workspace  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Change sets ads: propose/preview/apply/rollback")
    parser.add_argument("--root", default="", help="Workspace root (mặc định tự tìm)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("propose", help="Tạo đề xuất thay đổi")
    p.add_argument("--platform", required=True, choices=["google_ads", "meta_ads"])
    p.add_argument("--action", required=True)
    p.add_argument("--target", required=True, help="ID campaign/adset trên nền tảng")
    p.add_argument("--params", default="{}", help="JSON quy ước before/after")

    p = sub.add_parser("list", help="Liệt kê change sets")
    p.add_argument("--status", default="")

    p = sub.add_parser("preview", help="Xem trước thay đổi")
    p.add_argument("change_set_id", type=int)

    p = sub.add_parser("apply", help="Áp dụng (mặc định dry-run)")
    p.add_argument("change_set_id", type=int)
    p.add_argument("--by", default="", help="Tên người áp dụng/thực thi")
    p.add_argument("--live", action="store_true", help="Áp dụng thật (fail-closed khi thiếu credential)")

    p = sub.add_parser("rollback", help="Tạo change set đảo ngược cho bản đã APPLIED")
    p.add_argument("change_set_id", type=int)

    args = parser.parse_args()
    ws = find_workspace(args.root)
    if not ws:
        print("[!] Không tìm thấy Product OS workspace. Set PRODUCT_OS_ROOT hoặc --root.")
        return 2
    db = ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
    if not db.is_file():
        print(f"[!] Chưa có data mart: {db}. Chạy product-os setup trước.")
        return 1

    try:
        if args.cmd == "propose":
            params = json.loads(args.params)
            cs = create_change_set(db, args.platform, args.action, args.target, params)
            print(json.dumps(cs, ensure_ascii=False, indent=2))
            print(f"Bước tiếp: tạo approval gắn change_set_id={cs['id']} rồi người duyệt qua `product-os approvals`")
        elif args.cmd == "list":
            rows = list_change_sets(db, status=args.status.upper())
            if not rows:
                print("(không có change set)")
            for r in rows:
                print(f"#{r['id']} [{r['status']}] {r['platform']}.{r['action']} target={r['target_id']} "
                      f"dry_run={r['dry_run']} rollback_of={r['rollback_of']}")
        elif args.cmd == "preview":
            print(json.dumps(preview_change_set(db, args.change_set_id), ensure_ascii=False, indent=2))
        elif args.cmd == "apply":
            cs = apply_change_set(db, args.change_set_id, approved_by=args.by, live=args.live)
            print(json.dumps(cs, ensure_ascii=False, indent=2))
        elif args.cmd == "rollback":
            cs = rollback_change_set(db, args.change_set_id)
            print(json.dumps(cs, ensure_ascii=False, indent=2))
            print(f"Bước tiếp: duyệt change_set đảo ngược #{cs['id']} rồi apply như quy trình thường")
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"[!] {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
