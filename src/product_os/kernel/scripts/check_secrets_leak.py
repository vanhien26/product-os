#!/usr/bin/env python3
"""
PRODUCT OS - SECRET LEAK SCANNER

Quét các file văn bản trong repository (trừ tests/, .venv/, .git/, assets/, file mã hóa)
để chặn rò rỉ Private Key hoặc API Token dạng plaintext trước khi commit.

Usage:
    ./.venv/bin/python scripts/check_secrets_leak.py
    ./.venv/bin/python scripts/check_secrets_leak.py --target /path/to/dir
"""

import argparse
import re
import sys
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
SKIP_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
    "assets", "tests", "graphify-out",
}

SCAN_EXTS = {
    ".py", ".sh", ".yaml", ".yml", ".json", ".md", ".txt", ".sql", ".env", ".toml",
}

SECRET_PATTERNS = [
    ("PRIVATE_KEY", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("META_ACCESS_TOKEN", re.compile(r"\bEAAB[0-9A-Za-z]{20,}\b")),
    ("GOOGLE_API_KEY", re.compile(r"\bAIza[0-9A-Za-z\-_]{25,}\b")),
    ("OPENAI_OR_SK_KEY", re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9\-_]{20,}\b")),
    ("GITHUB_PAT", re.compile(r"\bghp_[A-Za-z0-9]{25,}\b")),
]


def scan_directory(root: Path) -> list[dict]:
    """Quét tìm plaintext secret trong thư mục root. Trả về danh sách phát hiện."""
    findings = []
    stack = [root]
    while stack:
        cur = stack.pop()
        try:
            entries = sorted(cur.iterdir(), key=lambda p: p.name)
        except OSError:
            continue
        for entry in entries:
            if entry.name in SKIP_DIRS:
                continue
            if entry.is_dir():
                stack.append(entry)
                continue
            if not entry.is_file():
                continue
            if entry.suffix not in SCAN_EXTS and not entry.name.startswith(".env"):
                continue
            if entry.name.endswith(".enc") or entry.name == "check_secrets_leak.py":
                continue
            try:
                text = entry.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel = str(entry.relative_to(root))
            for idx, line in enumerate(text.splitlines(), 1):
                for label, pat in SECRET_PATTERNS:
                    if pat.search(line):
                        findings.append({
                            "file": rel,
                            "line": idx,
                            "type": label,
                        })
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan repository for accidental plaintext secrets")
    parser.add_argument("--target", default=str(REPO_ROOT), help="Thư mục cần quét")
    args = parser.parse_args()

    target = Path(args.target).resolve()
    findings = scan_directory(target)
    if findings:
        print(f"[!] PHÁT HIỆN {len(findings)} RÒ RỈ SECRET TIỀM ẨN:")
        for item in findings:
            print(f"    - {item['file']}:{item['line']} [{item['type']}]")
        print("    -> Xóa secret plaintext và chuyển sang `product-os secrets set <KEY>`.")
        return 1
    print("[OK] Không phát hiện plaintext secret trong workspace.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
