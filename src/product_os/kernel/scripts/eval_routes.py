#!/usr/bin/env python3
"""Kiểm tra golden eval set và scorecard trước khi promote route LLM.

Chỉ kiểm tra cấu trúc và bằng chứng, không gọi provider. Provider duel là bước
thủ công hoặc chạy riêng; script này chặn việc đặt eval_status=passed khi chưa
có điểm thực tế.

Usage:
    ./.venv/bin/python scripts/eval_routes.py --check
    ./.venv/bin/python scripts/eval_routes.py --check --json
Exit:
    0  cấu trúc hợp lệ và mọi route passed đều có bằng chứng
    1  thiếu task, thiếu rubric hoặc scorecard không khớp
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from _ws import repo_src_candidates
for _p in repo_src_candidates():
    sys.path.insert(0, str(_p))

from product_os.eval_gate import load_yaml, validate  # noqa: E402

ROUTING_PATH = ROOT / "00_HARNESS_CORE" / "model_routing.yaml"
GOLDEN_PATH = ROOT / "07_ANALYTICS" / "eval" / "golden_tasks.yaml"
SCORECARD_PATH = ROOT / "07_ANALYTICS" / "eval" / "scorecard.yaml"


def render(result: dict[str, Any]) -> str:
    lines = [
        f"EVAL ROUTES: {'OK' if result['ok'] else 'FAIL'}",
        (
            f"routes={result['routes']} | tasks={result['tasks']} | "
            f"threshold={result['threshold']} | min_tasks={result['minimum_tasks']}"
        ),
        "",
        "Task theo route:",
    ]
    for name, count in sorted(result["per_route"].items()):
        lines.append(f"  - {name}: {count}")
    lines.append("")
    lines.append("Route đã passed: " + (", ".join(result["passed_routes"]) or "chưa có"))
    if result["errors"]:
        lines += ["", "Lỗi:"] + [f"  - {error}" for error in result["errors"]]
    if result["warnings"]:
        lines += ["", "Cảnh báo:"] + [f"  - {warning}" for warning in result["warnings"]]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Kiểm tra golden eval set và scorecard route")
    parser.add_argument("--check", action="store_true", help="Exit 1 nếu cấu trúc hoặc bằng chứng không hợp lệ")
    parser.add_argument("--json", action="store_true", help="In JSON")
    args = parser.parse_args()

    result = validate(load_yaml(ROUTING_PATH), load_yaml(GOLDEN_PATH), load_yaml(SCORECARD_PATH))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render(result))
    if args.check and not result["ok"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
