#!/usr/bin/env python3
"""Phát hiện link nội bộ gãy trong các file Markdown được git theo dõi.

Quét các pattern link: [text](path), [text](file:///abs/path), và tham chiếu
đường dẫn tương đối. Bỏ qua URL http(s), anchor-only (#...), và code fence.

Usage:
    ./.venv/bin/python scripts/check_knowledge_conflicts.py            # báo cáo
    ./.venv/bin/python scripts/check_knowledge_conflicts.py --max-broken 5  # exit 1 nếu vượt ngưỡng
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
IGNORE_DIRS = {".git", ".venv", "node_modules", "graphify-out", "_archive", "archive", ".agents"}
IGNORE_FILES = {"llms.txt"}


def tracked_md_files() -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z", "*.md"], cwd=ROOT,
            capture_output=True, text=True, check=True).stdout
    except Exception:
        return [p for p in ROOT.rglob("*.md") if not any(part in IGNORE_DIRS for part in p.parts)]
    files = []
    for f in out.split("\0"):
        if not f:
            continue
        p = ROOT / f
        if p.name in IGNORE_FILES:
            continue
        if any(part in IGNORE_DIRS for part in p.parts):
            continue
        files.append(p)
    return files


def normalize_target(raw: str, source: Path) -> Path | None:
    """Trả về Path tuyệt đối trong repo, hoặc None nếu là external/anchor."""
    target = raw.split("#")[0].strip()
    if not target:
        return None
    if target.startswith(("http://", "https://", "mailto:", "tel:")):
        return None
    if target.startswith("file://"):
        target = target[len("file://"):]
        p = Path(target)
        if not p.is_absolute():
            return None
        try:
            p.resolve().relative_to(ROOT.resolve())
        except ValueError:
            return None
        return p
    # đường dẫn tương đối
    return (source.parent / target).resolve()


def main() -> int:
    parser = argparse.ArgumentParser(description="Kiểm tra link nội bộ gãy trong Markdown")
    parser.add_argument("--max-broken", type=int, default=None,
                        help="Exit 1 nếu số link gãy vượt ngưỡng này")
    parser.add_argument("files", nargs="*", help="File cụ thể (mặc định: toàn bộ md tracked)")
    args = parser.parse_args()

    files = [Path(f).resolve() for f in args.files] if args.files else tracked_md_files()
    broken = []

    in_fence = False
    for fp in files:
        if not fp.is_file():
            continue
        try:
            lines = fp.read_text(encoding="utf-8", errors="ignore").splitlines()
        except Exception:
            continue
        in_fence = False
        for line_num, line in enumerate(lines, start=1):
            if line.lstrip().startswith(("```", "~~~")):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for m in LINK_RE.finditer(line):
                target = normalize_target(m.group(1), fp)
                if target is None:
                    continue
                if not target.exists():
                    broken.append((fp, line_num, m.group(1)))

    if not broken:
        print(f"[OK] Không phát hiện link nội bộ gãy trong {len(files)} file Markdown.")
        return 0

    print(f"[!] Phát hiện {len(broken)} link nội bộ gãy:\n")
    for fp, line_num, target in broken:
        rel = fp.relative_to(ROOT) if fp.is_relative_to(ROOT) else fp
        print(f"  {rel}:{line_num} -> {target}")

    if args.max_broken is not None and len(broken) > args.max_broken:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
