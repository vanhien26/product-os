"""Preflight gates cho AI Agent trước khi phân tích hoặc gọi LLM.

Mục tiêu: biến các quy chế trong 00_HARNESS_CORE thành trạng thái máy đọc được.
Agent gọi build_preflight() (qua CLI context, MCP hoặc scripts/agent_check.py)
để biết cổng nào đang đỏ trước khi đưa ra kết luận.

Nguyên tắc:
- Gate chỉ đọc, không ghi dữ liệu.
- `analysis_allowed=false` nghĩa là không được phân tích số liệu như dự án thật.
- `llm_allowed=false` nghĩa là không được gọi LLM qua model_routing.
- `ready=true` chỉ khi không có gate fail và analysis_allowed=true.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import re
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

PASS = "pass"
WARN = "warn"
FAIL = "fail"

# Package code (mcp_server.py, cli.py) luôn nằm cạnh file này, bất kể ws là
# kernel dir hay instance product-os/ đã materialize. ws/src/... không còn
# là layout hợp lệ sau khi tách kernel/workspace.
PKG_DIR = Path(__file__).resolve().parent
KERNEL_ROOT_INDEX = PKG_DIR / "kernel" / "00_HARNESS_CORE" / "FAST_ROUTING_INDEX.md"


def _repo_root(pkg_dir: Path = PKG_DIR) -> Path | None:
    """Repo root trong dev checkout (src/product_os -> repo). None khi cài
    site-packages."""
    if pkg_dir.parent.name == "src" and (pkg_dir.parent.parent / "pyproject.toml").is_file():
        return pkg_dir.parent.parent
    return None

TOKEN_RE = re.compile(r"\{\{[A-Z0-9_]+\}\}")


def _gate(
    name: str,
    status: str,
    message: str,
    next_action: str = "",
    *,
    blocks_analysis: bool = False,
    blocks_llm: bool = False,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "name": name,
        "status": status,
        "message": message,
        "next_action": next_action,
        "blocks_analysis": blocks_analysis,
        "blocks_llm": blocks_llm,
        "details": details or {},
    }


def _read_yaml(path: Path, default: Any) -> Any:
    try:
        if not path.is_file():
            return default
        return yaml.safe_load(path.read_text(encoding="utf-8")) or default
    except (OSError, yaml.YAMLError):
        return default


def _read_json(path: Path, default: Any) -> Any:
    try:
        if not path.is_file():
            return default
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _dataset_info(ws: Path) -> dict[str, Any]:
    db = ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
    info: dict[str, Any] = {
        "exists": db.is_file(),
        "mode": "missing",
        "last_ingest_at": None,
        "initialized_at": None,
    }
    if not db.is_file():
        return info
    try:
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            meta = dict(conn.execute("SELECT key, value FROM meta").fetchall())
        except sqlite3.Error:
            meta = {}
        finally:
            conn.close()
    except sqlite3.Error:
        info["mode"] = "unreadable"
        return info
    info["mode"] = meta.get("dataset_mode", "unknown")
    info["last_ingest_at"] = meta.get("last_ingest_at")
    info["initialized_at"] = meta.get("initialized_at")
    return info


def _check_context(ws: Path, cfg_raw: str) -> dict[str, Any]:
    if not (ws / "config.yaml").is_file():
        return _gate(
            "context",
            FAIL,
            "Thiếu config.yaml",
            "Chạy product-os intake",
            blocks_analysis=True,
        )
    tokens = sorted(set(TOKEN_RE.findall(cfg_raw)))
    if tokens:
        return _gate(
            "context",
            WARN,
            f"Template chưa instantiate: còn {len(tokens)} token chưa điền",
            "Chạy product-os intake hoặc xác nhận đang làm việc trên template",
            blocks_analysis=True,
            details={"template": True, "tokens": tokens[:12]},
        )
    return _gate(
        "context",
        PASS,
        "Project manifest đã instantiate",
        details={"template": False},
    )


def _check_dataset(info: dict[str, Any], allow_stale: bool = False) -> dict[str, Any]:
    if not info["exists"]:
        return _gate(
            "dataset",
            FAIL,
            "Chưa có 07_ANALYTICS/data/analytics.sqlite",
            "Chạy product-os setup",
            blocks_analysis=True,
        )
    mode = info.get("mode")
    if mode == "empty":
        return _gate(
            "dataset",
            WARN,
            "Dataset empty: chưa có dữ liệu thật",
            "Chạy product-os ingest hoặc product-os intake",
            blocks_analysis=True,
            details={"dataset_mode": mode},
        )
    if mode == "sample":
        return _gate(
            "dataset",
            WARN,
            "Dataset sample: cấm dùng để kết luận kinh doanh",
            "Nạp dữ liệu thật rồi chạy product-os query --check-dataset",
            blocks_analysis=True,
            details={"dataset_mode": mode},
        )
    if mode != "real":
        return _gate(
            "dataset",
            WARN,
            f"Dataset mode={mode}: chưa xác nhận dữ liệu thật",
            "Chạy product-os doctor và kiểm tra nguồn ingest",
            blocks_analysis=True,
            details={"dataset_mode": mode},
        )
    last = _parse_dt(info.get("last_ingest_at"))
    if not last:
        details = {"dataset_mode": mode, "last_ingest_at": None}
        if allow_stale:
            details["stale_override"] = True
            return _gate(
                "dataset",
                WARN,
                "Dataset real nhưng thiếu mốc last_ingest_at "
                "(override --allow-stale: cấm kết luận kỳ hiện tại)",
                "Ghi nhận override vào báo cáo; chạy product-os ingest lại để ghi mốc thời gian",
                details=details,
            )
        return _gate(
            "dataset",
            WARN,
            "Dataset real nhưng thiếu mốc last_ingest_at",
            "Chạy product-os ingest lại để ghi mốc thời gian, hoặc --allow-stale nếu chấp nhận rủi ro",
            blocks_analysis=True,
            details=details,
        )
    age = (datetime.now(timezone.utc) - last).days
    if age > 7:
        details = {"dataset_mode": mode, "age_days": age, "last_ingest_at": info.get("last_ingest_at")}
        if allow_stale:
            details["stale_override"] = True
            return _gate(
                "dataset",
                WARN,
                f"Dữ liệu thật nhưng lần ingest gần nhất cách đây {age} ngày "
                "(override --allow-stale: cấm kết luận kỳ hiện tại)",
                "Ghi nhận override vào báo cáo; chạy product-os ingest khi có thể",
                details=details,
            )
        return _gate(
            "dataset",
            WARN,
            f"Dữ liệu thật nhưng lần ingest gần nhất cách đây {age} ngày",
            "Chạy product-os ingest trước khi kết luận, hoặc --allow-stale nếu chấp nhận rủi ro",
            blocks_analysis=True,
            details=details,
        )
    return _gate(
        "dataset",
        PASS,
        "Dataset real và có lần ingest gần đây",
        details={"dataset_mode": mode, "last_ingest_at": info.get("last_ingest_at")},
    )


def _check_mcp() -> dict[str, Any]:
    if importlib.util.find_spec("mcp") is not None:
        return _gate("mcp", PASS, "Package mcp đã cài")
    return _gate(
        "mcp",
        WARN,
        "Thiếu package mcp: MCP server không khởi động được",
        "Chạy product-os setup hoặc ./.venv/bin/pip install -e .",
    )


def _cli_candidates(ws: Path) -> list[Path]:
    candidates = [ws / ".venv" / "bin" / "product-os"]
    repo = _repo_root()
    if repo is not None:
        candidates.append(repo / ".venv" / "bin" / "product-os")
    return candidates


def _check_cli(ws: Path) -> dict[str, Any]:
    for local in _cli_candidates(ws):
        if local.is_file():
            return _gate("cli", PASS, "product-os CLI sẵn sàng", details={"path": str(local)})
    found = shutil.which("product-os")
    if found:
        return _gate("cli", PASS, "product-os CLI sẵn sàng", details={"path": found})
    if importlib.util.find_spec("product_os") is not None:
        return _gate(
            "cli",
            PASS,
            "Package product_os import được (chạy qua python -m product_os.cli)",
            details={"mode": "importable"},
        )
    return _gate(
        "cli",
        WARN,
        "Chưa có product-os CLI trong .venv, PATH hoặc package import được",
        "Chạy product-os setup để cài editable package",
    )


def _check_routing(ws: Path) -> dict[str, Any]:
    from .eval_gate import validate as validate_eval_gate

    routing = _read_yaml(ws / "00_HARNESS_CORE" / "model_routing.yaml", {})
    routes = (routing or {}).get("routes") or {}
    if not routes:
        return _gate(
            "routing",
            FAIL,
            "Không đọc được danh sách route trong model_routing.yaml",
            "Kiểm tra file 00_HARNESS_CORE/model_routing.yaml",
            blocks_llm=True,
        )
    pending = sorted(name for name, cfg in routes.items() if cfg.get("eval_status") != "passed")
    eval_dir = ws / "07_ANALYTICS" / "eval"
    golden = _read_yaml(eval_dir / "golden_tasks.yaml", {})
    scorecard = _read_yaml(eval_dir / "scorecard.yaml", {})
    eval_result = validate_eval_gate(routing, golden, scorecard)
    details = {
        "routes": len(routes),
        "pending": pending,
        "eval_tasks": eval_result["tasks"],
        "eval_dir": eval_dir.is_dir(),
        "eval_errors": eval_result["errors"],
        "passed_routes": eval_result["passed_routes"],
    }
    if not eval_result["ok"]:
        message = "Golden set/scorecard không hợp lệ"
        if eval_result["errors"]:
            message += f": {eval_result['errors'][0]}"
        return _gate(
            "routing",
            WARN,
            message,
            "Chạy product-os eval-routes --check và bổ sung bằng chứng eval",
            blocks_llm=True,
            details=details,
        )
    if pending:
        return _gate(
            "routing",
            WARN,
            f"{len(pending)}/{len(routes)} route chưa qua eval; golden set có {eval_result['tasks']} task",
            "Chạy provider duel, cập nhật scorecard.yaml và eval_status=passed trước khi dùng LLM",
            blocks_llm=True,
            details=details,
        )
    return _gate("routing", PASS, f"{len(routes)} route đã qua eval", details=details)


def _check_freshness(ws: Path) -> dict[str, Any]:
    payload = _read_json(ws / "00_HARNESS_CORE" / "knowledge_freshness.json", {})
    if not payload:
        return _gate(
            "freshness",
            WARN,
            "Chưa có báo cáo knowledge freshness",
            "Chạy product-os knowledge-check",
            blocks_llm=True,
        )
    sources = payload.get("sources") or []
    if sources:
        # Nguồn chi tiết là chuẩn; summary có thể lệch nếu file bị sửa tay.
        statuses = [str(s.get("status")) for s in sources]
        stale = statuses.count("stale")
        unknown = statuses.count("unknown")
        missing = statuses.count("missing_file")
        future = statuses.count("future_date_anomaly")
        empty = statuses.count("empty_dataset")
    else:
        # Báo cáo cũ chỉ có summary: vẫn phải chặn nếu summary báo stale.
        summary = payload.get("summary") or {}
        stale = int(summary.get("stale_count", 0) or 0)
        unknown = int(summary.get("unknown_count", 0) or 0)
        missing = int(summary.get("missing_count", 0) or 0)
        future = int(summary.get("future_count", 0) or 0)
        empty = int(summary.get("empty_dataset_count", 0) or 0)
    blocked = sorted(
        str(s.get("id"))
        for s in sources
        if s.get("status") in ("stale", "unknown", "missing_file", "future_date_anomaly")
    )
    details = {
        "stale": stale,
        "unknown": unknown,
        "missing": missing,
        "future": future,
        "empty": empty,
        "blocked_sources": blocked[:15],
        "reference_date": payload.get("reference_date"),
    }
    bad = stale + unknown + missing + future
    if bad:
        message = f"{stale} stale, {unknown} unknown, {missing} missing, {future} future"
        if empty:
            message += f", {empty} empty dataset"
        return _gate(
            "freshness",
            WARN,
            message,
            "Chạy product-os knowledge-check; không dùng nguồn stale để kết luận kỳ hiện tại",
            blocks_llm=True,
            details=details,
        )
    return _gate("freshness", PASS, "Không có nguồn stale/unknown/missing", details=details)


def _load_capabilities(ws: Path) -> dict[str, Any]:
    data = _read_yaml(ws / "00_HARNESS_CORE" / "AGENT_CAPABILITIES.yaml", {})
    return (data or {}).get("capabilities") or {}


def _check_capabilities(ws: Path) -> dict[str, Any]:
    caps = _load_capabilities(ws)
    scripts = {
        path.relative_to(ws).as_posix()
        for path in (ws / "scripts").glob("*.py")
    }
    if not caps:
        return _gate(
            "capabilities",
            FAIL,
            "Không đọc được AGENT_CAPABILITIES.yaml",
            "Kiểm tra file capability registry",
            blocks_analysis=True,
            details={"registered": 0, "scripts": len(scripts), "unregistered": sorted(scripts)},
        )
    registered = {
        str(cfg.get("entrypoint"))
        for cfg in caps.values()
        if isinstance(cfg, dict) and cfg.get("entrypoint")
    }
    missing_targets = sorted(path for path in registered if not (ws / path).is_file())
    unregistered = sorted(scripts - registered)
    details = {
        "registered": len(registered),
        "scripts": len(scripts),
        "missing_targets": missing_targets,
        "unregistered": unregistered,
    }
    if missing_targets:
        return _gate(
            "capabilities",
            FAIL,
            f"{len(missing_targets)} entrypoint trong capability registry không tồn tại",
            "Sửa entrypoint trong 00_HARNESS_CORE/AGENT_CAPABILITIES.yaml",
            blocks_analysis=True,
            details=details,
        )
    if unregistered:
        return _gate(
            "capabilities",
            FAIL,
            f"{len(unregistered)} script chưa được đăng ký capability",
            "Đăng ký script vào AGENT_CAPABILITIES.yaml",
            blocks_analysis=True,
            details=details,
        )
    return _gate(
        "capabilities",
        PASS,
        f"{len(registered)} entrypoint đã đăng ký và tồn tại",
        details=details,
    )


def _check_safety(ws: Path) -> dict[str, Any]:
    safety = _read_yaml(ws / "00_HARNESS_CORE" / "AGENT_SAFETY_CONTRACT.yaml", {})
    if not safety:
        return _gate(
            "safety",
            FAIL,
            "Không đọc được AGENT_SAFETY_CONTRACT.yaml",
            "Khôi phục safety contract",
            blocks_analysis=True,
        )
    caps = _load_capabilities(ws)
    violations = sorted(
        name
        for name, cfg in caps.items()
        if isinstance(cfg, dict)
        and cfg.get("external_write")
        and not cfg.get("requires_approval")
    )
    if violations:
        return _gate(
            "safety",
            FAIL,
            f"{len(violations)} capability ghi bên ngoài nhưng thiếu approval",
            "Bật requires_approval hoặc hạ external_write",
            blocks_analysis=True,
            details={"violations": violations},
        )
    return _gate("safety", PASS, "Safety contract và external-write approval nhất quán")


def _check_evidence(ws: Path) -> dict[str, Any]:
    required = [
        "scripts/validate_evidence.py",
        "00_HARNESS_CORE/EVIDENCE_CONTRACT.md",
    ]
    missing = [path for path in required if not (ws / path).is_file()]
    if missing:
        return _gate(
            "evidence",
            FAIL,
            "Thiếu validator hoặc evidence contract",
            "Khôi phục scripts/validate_evidence.py và EVIDENCE_CONTRACT.md",
            blocks_analysis=True,
            details={"missing": missing},
        )
    return _gate("evidence", PASS, "Evidence validator và contract sẵn sàng")


def _mcp_tool_names(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return []
    names = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for dec in node.decorator_list:
            target = dec.func if isinstance(dec, ast.Call) else dec
            if isinstance(target, ast.Attribute) and target.attr == "tool":
                names.append(node.name)
    return sorted(set(names))


def _cli_commands(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return []
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "DISPATCH" for t in node.targets):
            continue
        if isinstance(node.value, ast.Dict):
            return sorted(
                str(key.value) for key in node.value.keys if isinstance(key, ast.Constant)
            )
    return []


def _check_docs(ws: Path, pkg_dir: Path | None = None) -> dict[str, Any]:
    pkg = pkg_dir or PKG_DIR
    # Index SSOT: ưu tiên bản workspace (instance đọc bản này), fallback kernel
    # canonical trong package (self-host/dev hoặc workspace thiếu file).
    index_candidates = [
        ws / "00_HARNESS_CORE" / "FAST_ROUTING_INDEX.md",
        KERNEL_ROOT_INDEX,
    ]
    index_path = next((p for p in index_candidates if p.is_file()), index_candidates[0])
    if not index_path.is_file():
        return _gate(
            "docs",
            FAIL,
            "Thiếu FAST_ROUTING_INDEX.md",
            "Khôi phục bảng định tuyến",
        )
    index = index_path.read_text(encoding="utf-8")
    # Inventory đếm từ source package thật (mcp_server.py/cli.py nằm cạnh
    # preflight.py), KHÔNG phải ws/src/... - layout đó không còn tồn tại sau
    # khi tách kernel/workspace và là nguyên nhân gate false-pass trước đây.
    tools = _mcp_tool_names(pkg / "mcp_server.py")
    commands = _cli_commands(pkg / "cli.py")
    # Khớp chính xác trong backtick để tránh "init" khớp nhầm "init_db".
    missing_tools = [name for name in tools if f"`{name}`" not in index]
    missing_commands = [name for name in commands if f"`product-os {name}`" not in index]
    # Bắt chiều thừa: token trong ô đầu của bảng MCP/CLI mà code không còn.
    # Chỉ đọc ô đầu của mỗi dòng bảng để cột mô tả (có backtick tham số)
    # không tạo dương tính giả.
    def _first_cell_tokens(section: str, pattern: str) -> set[str]:
        found: set[str] = set()
        for line in section.splitlines():
            cells = line.split("|")
            if len(cells) < 3:
                continue
            found.update(re.findall(pattern, cells[1]))
        return found

    mcp_section_match = re.search(
        r"##\s*MCP tools.*?(?=\n##\s*CLI commands|\Z)", index, re.S
    )
    cli_section_match = re.search(r"##\s*CLI commands.*?(?=\n##\s|\Z)", index, re.S)
    indexed_tools = (
        _first_cell_tokens(mcp_section_match.group(0), r"`([a-z_][a-z0-9_]*)`")
        if mcp_section_match else set()
    )
    indexed_commands = (
        _first_cell_tokens(cli_section_match.group(0), r"product-os\s+([a-z0-9-]+)")
        if cli_section_match else set()
    )
    extra_tools = sorted(indexed_tools - set(tools))
    extra_commands = sorted(indexed_commands - set(commands))
    # README: kiểm mọi bản tìm thấy (workspace + repo root dev checkout).
    readme_counts: dict[str, int] = {}
    readme_candidates = [ws / "README.md"]
    repo = _repo_root(pkg)
    if repo is not None:
        readme_candidates.append(repo / "README.md")
    for readme in readme_candidates:
        if not readme.is_file():
            continue
        match = re.search(r"(\d+)\s+MCP tools", readme.read_text(encoding="utf-8"))
        if match:
            readme_counts[str(readme)] = int(match.group(1))
    # Heading count trong index ("## MCP tools (38)") phải khớp inventory
    # thực tế - subset check bỏ sót tool thừa và số liệu header sai.
    heading_tools = re.search(r"##\s*MCP tools\s*\((\d+)\)", index)
    heading_commands = re.search(r"##\s*CLI commands\s*\((\d+)\)", index)
    heading_mismatch = []
    if heading_tools and int(heading_tools.group(1)) != len(tools):
        heading_mismatch.append(f"MCP tools ({heading_tools.group(1)}!={len(tools)})")
    if heading_commands and int(heading_commands.group(1)) != len(commands):
        heading_mismatch.append(f"CLI commands ({heading_commands.group(1)}!={len(commands)})")
    mismatched = {p: c for p, c in readme_counts.items() if c != len(tools)}
    details = {
        "mcp_tools": len(tools),
        "cli_commands": len(commands),
        "missing_tools": missing_tools,
        "missing_commands": missing_commands,
        "extra_tools": extra_tools,
        "extra_commands": extra_commands,
        "heading_mismatch": heading_mismatch,
        "readme_mcp_counts": readme_counts,
        "index_path": str(index_path),
    }
    doc_errors = []
    if missing_tools or missing_commands:
        doc_errors.append(
            f"FAST_ROUTING thiếu {len(missing_tools)} MCP tool và {len(missing_commands)} CLI command"
        )
    if heading_mismatch:
        doc_errors.append("Heading count lệch: " + ", ".join(heading_mismatch))
    if extra_tools or extra_commands:
        doc_errors.append(
            f"FAST_ROUTING thừa {len(extra_tools)} MCP tool và "
            f"{len(extra_commands)} CLI command không còn trong code"
        )
    if mismatched:
        desc = ", ".join(f"{Path(p).name}={c}" for p, c in mismatched.items())
        doc_errors.append(f"README ghi {desc} MCP tools nhưng code có {len(tools)}")
    if doc_errors:
        return _gate(
            "docs",
            FAIL,
            "; ".join(doc_errors),
            "Đồng bộ FAST_ROUTING_INDEX.md và README theo inventory thực tế",
            details=details,
        )
    return _gate("docs", PASS, "Routing index phủ đủ MCP tools và CLI commands", details=details)


def _check_skills(ws: Path) -> dict[str, Any]:
    skills = sorted((ws / ".agents" / "skills").glob("*/SKILL.md"))
    if not skills:
        return _gate(
            "skills",
            WARN,
            "Không tìm thấy skill nào trong .agents/skills",
            "Kiểm tra thư mục skill",
        )
    invalid = []
    for path in skills:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            invalid.append(path.parent.name)
            continue
        if not re.search(r"^name:\s*\S+", text, re.MULTILINE) or not re.search(
            r"^description:\s*\S+", text, re.MULTILINE
        ):
            invalid.append(path.parent.name)
    if invalid:
        return _gate(
            "skills",
            FAIL,
            f"{len(invalid)} skill thiếu frontmatter name/description",
            "Bổ sung frontmatter cho SKILL.md",
            details={"invalid": sorted(invalid)},
        )
    return _gate("skills", PASS, f"{len(skills)} skill có frontmatter hợp lệ")


def build_preflight(ws: Path, allow_stale: bool = False) -> dict[str, Any]:
    """Chạy toàn bộ gate và trả về trạng thái cho agent.

    allow_stale: override cho dataset cũ (>7 ngày). Nguồn override:
    tham số trực tiếp, env PRODUCT_OS_ALLOW_STALE=1, hoặc flag
    --allow-stale của agent_check. Override chỉ hạ WARN xuống có ghi
    nhận, KHÔNG mở lại blocks_analysis.
    """
    ws = ws.resolve()
    if not allow_stale:
        allow_stale = os.environ.get("PRODUCT_OS_ALLOW_STALE", "").strip() in ("1", "true", "yes")
    cfg_path = ws / "config.yaml"
    cfg_raw = cfg_path.read_text(encoding="utf-8") if cfg_path.is_file() else ""
    gates = [
        _check_context(ws, cfg_raw),
        _check_dataset(_dataset_info(ws), allow_stale=allow_stale),
        _check_mcp(),
        _check_cli(ws),
        _check_routing(ws),
        _check_freshness(ws),
        _check_capabilities(ws),
        _check_safety(ws),
        _check_evidence(ws),
        _check_docs(ws),
        _check_skills(ws),
    ]
    fails = [gate for gate in gates if gate["status"] == FAIL]
    analysis_blocks = [
        gate
        for gate in gates
        if gate["status"] != PASS and gate["blocks_analysis"]
    ]
    analysis_allowed = not analysis_blocks
    ready = analysis_allowed and not fails
    routing = next(gate for gate in gates if gate["name"] == "routing")
    llm_blocked = any(
        gate["status"] != PASS and gate["blocks_llm"] for gate in gates
    )
    llm_allowed = ready and routing["status"] == PASS and not llm_blocked
    # mcp_ready = MCP package + server module import được. CLI là tín hiệu
    # riêng (gate 'cli'), không được kéo mcp_ready xuống false khi CLI chỉ
    # thiếu entry point nhưng package vẫn chạy được qua python -m.
    mcp_ready = (
        next(gate for gate in gates if gate["name"] == "mcp")["status"] == PASS
        and importlib.util.find_spec("product_os.mcp_server") is not None
    )
    blocking_reasons = [
        f"{gate['name']}: {gate['message']}"
        for gate in gates
        if gate["status"] == FAIL
        or (gate["status"] != PASS and gate["blocks_analysis"])
    ]
    warnings = [
        f"{gate['name']}: {gate['message']}"
        for gate in gates
        if gate["status"] == WARN and not gate["blocks_analysis"]
    ]
    next_actions: list[str] = []
    for gate in gates:
        action = gate.get("next_action")
        if gate["status"] != PASS and action and action not in next_actions:
            next_actions.append(action)
    counts = {status: sum(1 for gate in gates if gate["status"] == status) for status in (PASS, WARN, FAIL)}
    return {
        "version": 1,
        "workspace": str(ws),
        "ready": ready,
        "analysis_allowed": analysis_allowed,
        "allow_stale": allow_stale,
        "llm_allowed": llm_allowed,
        "mcp_ready": mcp_ready,
        "counts": counts,
        "gates": gates,
        "blocking_reasons": blocking_reasons,
        "warnings": warnings,
        "next_actions": next_actions,
    }
