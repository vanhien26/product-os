#!/usr/bin/env python3
"""Kiểm tra Project Manifest đã instantiate hay còn ở trạng thái template.

Exit code:
  0 = đã instantiate, không còn token {{...}}
  2 = còn token template, chưa được dùng để phân tích như dự án thật
  1 = lỗi đọc file

Usage:
    ./.venv/bin/python scripts/check_project_state.py
"""

import re
import sys
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
ROOT = WS_ROOT
CONFIG_PATH = ROOT / "config.yaml"
TOKEN_RE = re.compile(r"\{\{[A-Z0-9_]+\}\}")


def main() -> int:
    if not CONFIG_PATH.is_file():
        print(f"[!] Không thấy {CONFIG_PATH}")
        return 1

    text = CONFIG_PATH.read_text(encoding="utf-8")
    tokens = sorted(set(TOKEN_RE.findall(text)))

    if tokens:
        print(f"[TEMPLATE] config.yaml còn {len(tokens)} token chưa điền:")
        for token in tokens:
            print(f"  - {token}")
        print("[!] Chưa instantiate. Không dùng config này để phân tích như dự án thật.")
        print("    Chạy: ./.venv/bin/python scripts/init_project.py")
        return 2

    print("[INSTANTIATED] config.yaml không còn token template.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
