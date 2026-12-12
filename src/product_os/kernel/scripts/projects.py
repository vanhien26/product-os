#!/usr/bin/env python3
"""Liệt kê portfolio dự án (workspace con) kèm trạng thái dataset, quyết định và Knowledge Base.

Chạy:
    ./.venv/bin/python scripts/projects.py [--dir <thu_muc_goc>] [--json]

Thư mục gốc là nơi chứa các workspace dự án, hoặc trỏ thẳng vào một workspace.
Env thay thế: PRODUCT_OS_PROJECTS_DIR.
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

from product_os.portfolio import list_projects  # noqa: E402


def render(result: dict) -> str:
    lines = [f"PROJECTS ({result['count']}) under {result['root']}"]
    for p in result["projects"]:
        kb = p["knowledge_base"]
        kb_text = "chưa có báo cáo freshness" if kb is None else (
            f"KB {kb['total']} nguồn, stale={kb['stale']}, unknown={kb['unknown']}"
        )
        tmpl = " [template]" if p["is_template"] else ""
        lines.append(
            f"- {p['name']}{tmpl} | owner={p['owner'] or 'chưa xác định'} | "
            f"dataset={p['dataset']['mode']} ingest={p['dataset']['last_ingest_at']} | "
            f"quyết định mở={p['decisions']['in_progress']} quá hạn={p['decisions']['overdue']} | {kb_text}"
        )
        lines.append(f"    path: {p['path']}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Liệt kê portfolio dự án")
    parser.add_argument("--dir", default="", help="Thư mục gốc chứa các workspace dự án")
    parser.add_argument("--json", action="store_true", help="Chỉ in JSON")
    args = parser.parse_args()
    result = list_projects(args.dir)
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
