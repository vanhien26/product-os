#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scripts/guard_vocabulary.py
---------------------------
Bộ lọc và bảo vệ từ ngữ chuẩn mực (Strict Vocabulary Guard SSOT) cho Product OS.
Ngăn chặn và cảnh báo các từ ngữ sượng, AI buzzwords, En-dash/Em-dash, Priority tags (P0-P3),
và các thuật ngữ không chuẩn mực trong tài liệu PRD, BRD, Report và Markdown mới hoặc đang cập nhật.

Sử dụng:
    ./.venv/bin/python scripts/guard_vocabulary.py --staged          # Quét các file đang stage git
    ./.venv/bin/python scripts/guard_vocabulary.py --changed         # Quét các file mới/sửa đổi
    ./.venv/bin/python scripts/guard_vocabulary.py --check [files]   # Quét file/thư mục cụ thể
    ./.venv/bin/python scripts/guard_vocabulary.py --all             # Quét toàn bộ .md được git theo dõi
    ./.venv/bin/python scripts/guard_vocabulary.py --all --rule EN_EM_DASH  # Chỉ một rule
    ./.venv/bin/python scripts/guard_vocabulary.py --install-hook    # Cài đặt git pre-commit hook
    ./.venv/bin/python scripts/guard_vocabulary.py --fix [files]     # Tự động thay thế các từ cấm
"""

import sys
import os
import re
import argparse
import subprocess
from pathlib import Path
from typing import List, Tuple, Dict, Any, Optional


import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
from vocabulary_rules import IGNORE_DIRS, IGNORE_FILES, RULES  # noqa: E402

# Domain pack có thể dùng P1-P4... làm mã định danh (Pillar, Phase, hạng mục).
# Khai báo đường dẫn file tương đối được miễn rule PRIORITY_TAG tại đây,
# hoặc thêm cơ chế đọc từ config.yaml khi cần.
PILLAR_CODE_FILES: set = set()

class VocabularyGuard:
    def __init__(self, workspace_root: Optional[Path] = None):
        if workspace_root is None:
            workspace_root = Path(__file__).resolve().parent.parent
        self.workspace_root = workspace_root

    rule_filter: Optional[set] = None

    def get_all_tracked_files(self) -> List[Path]:
        """Toàn bộ file markdown đang được git theo dõi (quét cả vi phạm cũ, không chỉ file đang sửa)."""
        try:
            out = subprocess.run(["git", "ls-files", "-z", "*.md"], cwd=self.workspace_root,
                                 capture_output=True, text=True, check=True).stdout
        except Exception:
            return []
        return [self.workspace_root / f for f in out.split("\0") if f and not self.is_ignored(self.workspace_root / f)]

    def is_ignored(self, file_path: Path) -> bool:
        """Kiểm tra file hoặc đường dẫn có nằm trong danh sách bỏ qua không."""
        if file_path.name in IGNORE_FILES:
            return True
        for part in file_path.parts:
            if part in IGNORE_DIRS:
                return True
        return False

    def check_file(self, file_path: Path) -> List[Dict[str, Any]]:
        """Quét 1 file cụ thể và trả về danh sách các vi phạm."""
        violations = []
        if self.is_ignored(file_path):
            return violations

        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()
        except Exception as e:
            return violations

        rel_path = file_path.relative_to(self.workspace_root).as_posix() if file_path.is_relative_to(self.workspace_root) else str(file_path)
        active_rules = [r for r in RULES if not self.rule_filter or r["id"] in self.rule_filter]
        in_fence = False
        for line_num, line in enumerate(lines, start=1):
            if line.lstrip().startswith(("```", "~~~")):
                in_fence = not in_fence
            for rule in active_rules:
                # P0-P3 trong code fence (Mermaid node/subgraph ID, sơ đồ ASCII) là định danh, không phải nhãn ưu tiên
                if rule["id"] == "PRIORITY_TAG" and in_fence:
                    continue
                # Rule cảnh báo không quét trong code fence và bỏ qua dòng thuộc ngoại lệ (ngày, nguồn, link)
                if rule.get("severity") == "warn":
                    if in_fence:
                        continue
                    if rule.get("exempt") and re.search(rule["exempt"], line, flags=re.IGNORECASE):
                        continue
                pattern = rule["pattern"]
                matches = list(re.finditer(pattern, line, flags=rule["flags"]))
                for match in matches:
                    matched_text = match.group(0)
                    # Ngoại lệ hợp lý: ký tự được trích dẫn trong backtick (`–`) để định nghĩa luật,
                    # hoặc nằm bên trong một URL. Không bỏ qua cả dòng chỉ vì dòng có chứa link.
                    if rule["id"] == "PRIORITY_TAG":
                        # Mã giai đoạn / điều kiện / Pillar (P1-P4...) là định danh, không phải nhãn ưu tiên
                        if re.search(r"(?i)(giai\s+đoạn|phase|pre-condition|pillar|trụ\s+cột)\s*$", line[: match.start()]):
                            continue
                        # File thuộc PILLAR_CODE_FILES dùng P1-P4 làm mã định danh. P0 vẫn bị chặn.
                        if rel_path in PILLAR_CODE_FILES and matched_text.upper() in ("P1", "P2", "P3"):
                            continue
                    if rule["id"] == "EN_EM_DASH":
                        st, en = match.start(), match.end()
                        if st > 0 and en < len(line) and line[st - 1] == "`" and line[en] == "`":
                            continue
                        if any(u.start() <= st < u.end() for u in re.finditer(r"(?:https?|file)://\S+", line)):
                            continue

                    violations.append({
                        "file": str(file_path.relative_to(self.workspace_root) if file_path.is_relative_to(self.workspace_root) else file_path),
                        "abs_path": file_path,
                        "line": line_num,
                        "col": match.start() + 1,
                        "rule_id": rule["id"],
                        "matched": matched_text,
                        "desc": rule["desc"],
                        "replacement": rule["replacement"],
                        "line_content": line.strip(),
                        "auto_fix": rule["auto_fix"],
                        "severity": rule.get("severity", "block"),
                    })

        return violations

    def get_staged_files(self) -> List[Path]:
        """Lấy danh sách các file markdown đang staged trong git."""
        try:
            res = subprocess.run(
                ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"],
                cwd=str(self.workspace_root),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=True
            )
            files = []
            for line in res.stdout.strip().split("\n"):
                line = line.strip()
                if line and (line.endswith(".md") or line.endswith(".txt")):
                    p = self.workspace_root / line
                    if p.is_file():
                        files.append(p)
            return files
        except Exception:
            return []

    def get_changed_files(self) -> List[Path]:
        """Lấy danh sách các file markdown mới hoặc bị thay đổi trong git working tree."""
        try:
            res = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=str(self.workspace_root),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=True
            )
            files = []
            for line in res.stdout.strip().split("\n"):
                if not line.strip():
                    continue
                # Format: XY PATH
                parts = line.strip().split(maxsplit=1)
                if len(parts) == 2:
                    file_str = parts[1]
                    if file_str.endswith(".md") or file_str.endswith(".txt"):
                        p = self.workspace_root / file_str
                        if p.is_file():
                            files.append(p)
            return files
        except Exception:
            return []

    def scan_directories(self, target_dirs: List[str]) -> List[Path]:
        """Quét toàn bộ file markdown trong các thư mục chỉ định."""
        files = []
        for d in target_dirs:
            dp = self.workspace_root / d
            if dp.is_dir():
                for p in dp.rglob("*.md"):
                    if not self.is_ignored(p):
                        files.append(p)
        return files

    def install_git_hook(self) -> bool:
        """Cài đặt pre-commit hook vào .git/hooks/pre-commit."""
        hook_path = self.workspace_root / ".git" / "hooks" / "pre-commit"
        hook_content = """#!/usr/bin/env bash
# Product OS - Pre-commit Strict Vocabulary Guard Hook
PYTHON="./.venv/bin/python"
if [ ! -f "$PYTHON" ]; then
    PYTHON="python3"
fi

$PYTHON scripts/guard_vocabulary.py --staged
EXIT_CODE=$?

if [ $EXIT_CODE -ne 0 ]; then
    echo ""
    echo "❌ [STRICT GUARD BLOCKED] Phát hiện từ ngữ bị cấm hoặc vi phạm quy chuẩn văn phong!"
    echo "💡 Xem hướng dẫn sửa ở trên hoặc chạy: ./.venv/bin/python scripts/guard_vocabulary.py --staged"
    exit 1
fi
exit 0
"""
        try:
            hook_path.parent.mkdir(parents=True, exist_ok=True)
            with open(hook_path, "w", encoding="utf-8") as f:
                f.write(hook_content)
            # Gán quyền thực thi
            os.chmod(hook_path, 0o755)
            print(f"✅ Đã cài đặt git pre-commit hook thành công tại: {hook_path}")
            return True
        except Exception as e:
            print(f"❌ Không thể cài đặt hook: {e}")
            return False

    def auto_fix_files(self, files: List[Path]) -> int:
        """Tự động sửa các từ ngữ vi phạm có thể fix an toàn."""
        total_fixed = 0
        for fp in files:
            if self.is_ignored(fp):
                continue
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    content = f.read()

                orig_content = content
                for rule in RULES:
                    if rule["auto_fix"]:
                        pattern = rule["pattern"]
                        # Thực hiện thay thế
                        content = re.sub(pattern, rule["auto_fix"], content, flags=rule["flags"])

                if content != orig_content:
                    with open(fp, "w", encoding="utf-8") as f:
                        f.write(content)
                    print(f"🛠️ Đã tự động cập nhật: {fp.relative_to(self.workspace_root)}")
                    total_fixed += 1
            except Exception as e:
                print(f"❌ Lỗi khi sửa file {fp}: {e}")
        return total_fixed

def main():
    parser = argparse.ArgumentParser(description="Strict Vocabulary Guard for Product OS")
    parser.add_argument("--staged", action="store_true", help="Kiểm tra các file đang staged trong git")
    parser.add_argument("--changed", action="store_true", help="Kiểm tra các file đang sửa đổi trong git")
    parser.add_argument("--install-hook", action="store_true", help="Cài đặt git pre-commit hook")
    parser.add_argument("--fix", action="store_true", help="Tự động sửa các lỗi từ ngữ an toàn")
    parser.add_argument("--check", nargs="*", help="Kiểm tra các file hoặc thư mục chỉ định")
    parser.add_argument("--all", action="store_true", help="Kiểm tra toàn bộ file markdown được git theo dõi (bắt cả vi phạm cũ)")
    parser.add_argument("--rule", action="append", help="Chỉ áp dụng rule ID chỉ định (lặp lại được), ví dụ --rule EN_EM_DASH")

    args = parser.parse_args()
    guard = VocabularyGuard()
    if args.rule:
        guard.rule_filter = set(args.rule)

    if args.install_hook:
        guard.install_git_hook()
        sys.exit(0)

    files_to_check = []
    if args.all:
        files_to_check = guard.get_all_tracked_files()
    elif args.staged:
        files_to_check = guard.get_staged_files()
        if not files_to_check:
            print("ℹ️ Không có file markdown nào đang staged trong git.")
            sys.exit(0)
    elif args.changed:
        files_to_check = guard.get_changed_files()
        if not files_to_check:
            print("ℹ️ Không có file markdown nào bị sửa đổi trong git working tree.")
            sys.exit(0)
    elif args.check:
        for c in args.check:
            cp = Path(c).resolve()
            if cp.is_file():
                files_to_check.append(cp)
            elif cp.is_dir():
                for p in cp.rglob("*.md"):
                    if not guard.is_ignored(p):
                        files_to_check.append(p)
    else:
        # Mặc định: quét toàn bộ file markdown được git theo dõi
        files_to_check = guard.get_all_tracked_files()
        if not files_to_check:
            files_to_check = guard.scan_directories(
                ["00_HARNESS_CORE", "01_STRATEGIC_PLAN", "02_FRAMEWORKS",
                 "06_PRD_SPECS", "08_DECISION_LOG"])

    if args.fix:
        print(f"🚀 Bắt đầu tự động sửa {len(files_to_check)} files...")
        fixed_count = guard.auto_fix_files(files_to_check)
        print(f"✅ Hoàn tất sửa {fixed_count} files.")
        sys.exit(0)

    # Tiến hành kiểm tra
    total_violations = 0
    violations_by_file: Dict[str, List[Dict[str, Any]]] = {}

    warnings_by_file: Dict[str, List[Dict[str, Any]]] = {}
    total_warnings = 0

    for fp in files_to_check:
        all_v = guard.check_file(fp)
        block_v = [v for v in all_v if v["severity"] != "warn"]
        warn_v = [v for v in all_v if v["severity"] == "warn"]
        if block_v:
            violations_by_file[str(fp)] = block_v
            total_violations += len(block_v)
        if warn_v:
            warnings_by_file[str(fp)] = warn_v
            total_warnings += len(warn_v)

    # Cảnh báo chỉ để người viết rà lại, không làm fail commit
    if total_warnings:
        print(f"⚠️ [VOCABULARY GUARD WARNINGS] {total_warnings} cảnh báo (không chặn commit):")
        for f_path, w_list in warnings_by_file.items():
            rel_path = Path(f_path).relative_to(guard.workspace_root) if Path(f_path).is_relative_to(guard.workspace_root) else f_path
            print(f"\n📄 {rel_path} ({len(w_list)} cảnh báo):")
            for v in w_list:
                print(f"  • Dòng {v['line']}:{v['col']} [{v['rule_id']}] Cụm từ: \"{v['matched']}\"")
                print(f"    ↳ Lý do: {v['desc']}")
                print(f"    ↳ Gợi ý: {v['replacement']}")
        print()

    if total_violations == 0:
        print(f"✅ [VOCABULARY GUARD PASSED] Toàn bộ {len(files_to_check)} files đã kiểm tra hoàn toàn sạch, đạt chuẩn mực!")
        sys.exit(0)

    print("=" * 80)
    print(f"❌ [VOCABULARY GUARD FAILED] Phát hiện {total_violations} vi phạm từ ngữ trong {len(violations_by_file)} files:")
    print("=" * 80)

    for f_path, v_list in violations_by_file.items():
        rel_path = Path(f_path).relative_to(guard.workspace_root) if Path(f_path).is_relative_to(guard.workspace_root) else f_path
        print(f"\n📄 {rel_path} ({len(v_list)} lỗi):")
        for v in v_list:
            print(f"  • Dòng {v['line']}:{v['col']} [{v['rule_id']}] Từ vi phạm: \"{v['matched']}\"")
            print(f"    ↳ Lý do: {v['desc']}")
            print(f"    ↳ Đề xuất: {v['replacement']}")
            print(f"    ↳ Trích dẫn: {v['line_content'][:100]}...")

    print("\n" + "=" * 80)
    print("💡 Hướng xử lý:")
    print("1. Chỉnh sửa thủ công theo đề xuất ở trên.")
    print("2. Hoặc chạy tự động thay thế an toàn: ./.venv/bin/python scripts/guard_vocabulary.py --fix [files]")
    print("=" * 80)
    sys.exit(1)

if __name__ == "__main__":
    main()
