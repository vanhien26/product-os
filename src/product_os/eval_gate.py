"""Eval gate cho model routing: kiểm tra golden set và scorecard.

Dùng chung bởi scripts/eval_routes.py và preflight để tránh lệch logic.
Không gọi provider; chỉ đọc cấu trúc và bằng chứng.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def validate(routing: dict[str, Any], golden: dict[str, Any], scorecard: dict[str, Any]) -> dict[str, Any]:
    routes = (routing.get("routes") or {})
    tasks = (golden.get("tasks") or [])
    threshold_raw = scorecard.get("threshold") or (golden.get("scoring") or {}).get("threshold")
    threshold = float(threshold_raw) if threshold_raw is not None else 0.8
    minimum_tasks = int(scorecard.get("minimum_tasks") or 2)
    errors: list[str] = []
    warnings: list[str] = []

    if len(tasks) < 10:
        errors.append(f"Golden set chỉ có {len(tasks)} task, cần tối thiểu 10")
    if not routes:
        errors.append("Không đọc được routes trong model_routing.yaml")

    seen: set[str] = set()
    per_route: dict[str, int] = {name: 0 for name in routes}
    for task in tasks:
        if not isinstance(task, dict):
            errors.append("Task không phải object")
            continue
        task_id = str(task.get("id") or "")
        activity = str(task.get("activity") or "")
        if not task_id:
            errors.append("Task thiếu id")
        elif task_id in seen:
            errors.append(f"Task id trùng: {task_id}")
        seen.add(task_id)
        if activity not in routes:
            errors.append(f"Task {task_id} có activity không tồn tại: {activity}")
        else:
            per_route[activity] += 1
        if not str(task.get("prompt") or "").strip():
            errors.append(f"Task {task_id} thiếu prompt")
        rubric = task.get("rubric")
        if not isinstance(rubric, list) or len(rubric) < 2:
            errors.append(f"Task {task_id} cần ít nhất 2 rubric item")
        if not task.get("must_include"):
            errors.append(f"Task {task_id} thiếu must_include")

    for name, count in per_route.items():
        if count < minimum_tasks:
            errors.append(f"Route {name} chỉ có {count} task, cần tối thiểu {minimum_tasks}")

    score_routes = (scorecard.get("routes") or {})
    passed = [name for name, cfg in routes.items() if str(cfg.get("eval_status")) == "passed"]
    for name in passed:
        entry = score_routes.get(name) or {}
        score = entry.get("score")
        evaluated = int(entry.get("tasks") or 0)
        if score is None:
            errors.append(f"Route {name} đặt passed nhưng scorecard chưa có score")
            continue
        if float(score) < threshold:
            errors.append(f"Route {name} score {score} < threshold {threshold}")
        if evaluated < minimum_tasks:
            errors.append(f"Route {name} scorecard mới có {evaluated} task đã chấm")

    if not scorecard:
        warnings.append("Chưa có scorecard.yaml: mọi route phải giữ eval_status=pending")
    if not passed:
        warnings.append("Chưa route nào passed: LLM bị chặn cho tới khi có provider duel")

    return {
        "ok": not errors,
        "routes": len(routes),
        "tasks": len(tasks),
        "threshold": threshold,
        "minimum_tasks": minimum_tasks,
        "per_route": per_route,
        "passed_routes": passed,
        "errors": errors,
        "warnings": warnings,
    }
