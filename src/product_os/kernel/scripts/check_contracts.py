#!/usr/bin/env python3
"""check_contracts.py - Kiểm tra tính toàn vẹn của agent contracts.

6 nhóm check (exit 1 nếu có FAIL):

1. PENDING ROUTES: route trong model_routing.yaml có eval_status hợp lệ;
   route 'passed' phải có scorecard evidence (dùng eval_gate.validate);
   llm_client.py phải chứa gate chặn route chưa eval.

2. CAPABILITY COVERAGE: mọi entrypoint trong AGENT_CAPABILITIES.yaml tồn
   tại; mọi script trong scripts/ được cover bởi capability/CLI/whitelist;
   mọi CLI command trong DISPATCH trỏ tới file tồn tại.

3. APPROVAL RIGHTS: external_write=true bắt buộc requires_approval=true;
   script mutating (ghi DB quyết định, gọi external, quản lý secret) phải
   requires_approval=true; safety contract phải có mutating_actions.

5. EVAL SET: 07_ANALYTICS/eval/contract_tasks.yaml >= 10 task, mỗi
   expected target resolve được (capability/script/cli/skill/file).

6. MCP TOOL REGISTRY: AGENT_MCP_TOOLS.yaml phủ exact set @mcp.tool() trong
   mcp_server.py; requires_approval=true phải có decorator enforcement.

Usage:
    ./.venv/bin/python scripts/check_contracts.py [--json]
"""

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from _ws import repo_src_candidates
for _p in repo_src_candidates():
    sys.path.insert(0, str(_p))

CAPS_PATH = ROOT / "00_HARNESS_CORE" / "AGENT_CAPABILITIES.yaml"
SAFETY_PATH = ROOT / "00_HARNESS_CORE" / "AGENT_SAFETY_CONTRACT.yaml"
ROUTING_PATH = ROOT / "00_HARNESS_CORE" / "model_routing.yaml"
MCP_TOOLS_PATH = ROOT / "00_HARNESS_CORE" / "AGENT_MCP_TOOLS.yaml"
GOLDEN_PATH = ROOT / "07_ANALYTICS" / "eval" / "golden_tasks.yaml"
SCORECARD_PATH = ROOT / "07_ANALYTICS" / "eval" / "scorecard.yaml"
CONTRACT_TASKS_PATH = ROOT / "07_ANALYTICS" / "eval" / "contract_tasks.yaml"
ROUTING_INDEX_PATH = ROOT / "00_HARNESS_CORE" / "FAST_ROUTING_INDEX.md"
# Package dir: ưu tiên import product_os (đúng ở cả kernel layout
# src/product_os/kernel/scripts/ lẫn instance materialized product-os/scripts/).
# Fallback parents[2] cho trường hợp import thất bại.
try:
    import product_os as _pkg
    PKG_DIR = Path(_pkg.__file__).resolve().parent
except Exception:
    PKG_DIR = Path(__file__).resolve().parents[2]
CLI_PATH = PKG_DIR / "cli.py"
MCP_SERVER_PATH = PKG_DIR / "mcp_server.py"
LLM_CLIENT_PATH = ROOT / "scripts" / "llm_client.py"

# Script được phép tồn tại mà không cần capability entry (hạ tầng, không phải
# năng lực agent gọi trực tiếp).
NON_CAPABILITY_SCRIPTS = {
    "verify.sh", "__pycache__",
}
NON_CAPABILITY_PATTERNS = (
    "test_",           # test files
    "check_contracts", # chính script này - tự tham chiếu qua verify
)
# Script mutating bắt buộc requires_approval=true
MUTATING_ENTRYPOINTS = {
    "scripts/track_decisions.py",
    "scripts/init_project.py",
    "scripts/llm_client.py",
    "scripts/loop.py",
    "scripts/lib/secrets_vault.py",
}


def load_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def check_pending_routes() -> tuple[list, list]:
    """Trả (errors, warnings)."""
    errors, warnings = [], []
    routing = load_yaml(ROUTING_PATH)
    routes = routing.get("routes") or {}
    if not routes:
        errors.append("model_routing.yaml không có routes")
        return errors, warnings

    valid_status = {"pending", "passed"}
    pending, passed = [], []
    for name, cfg in routes.items():
        status = str(cfg.get("eval_status", ""))
        if status not in valid_status:
            errors.append(f"Route {name}: eval_status='{status}' không hợp lệ "
                          f"(chỉ nhận pending|passed)")
        elif status == "pending":
            pending.append(name)
        else:
            passed.append(name)

    # Route passed phải có scorecard evidence - tái dùng eval_gate.validate
    try:
        from product_os.eval_gate import validate as eval_validate
        golden = load_yaml(GOLDEN_PATH)
        scorecard = load_yaml(SCORECARD_PATH)
        result = eval_validate(routing, golden, scorecard)
        for e in result.get("errors", []):
            errors.append(f"eval_gate: {e}")
    except ImportError:
        warnings.append("Không import được eval_gate - bỏ qua scorecard check")

    # Gate phải tồn tại trong code: llm_client chặn route chưa eval
    if LLM_CLIENT_PATH.is_file():
        src = LLM_CLIENT_PATH.read_text(encoding="utf-8")
        if "eval_status" not in src or "allow_unevaluated" not in src:
            errors.append("llm_client.py thiếu gate chặn route eval_status!=passed")
    else:
        errors.append("Thiếu scripts/llm_client.py")

    if passed and not load_yaml(SCORECARD_PATH):
        errors.append("Có route passed nhưng thiếu scorecard.yaml")

    warnings.append(f"{len(pending)}/{len(routes)} route đang pending "
                    f"(bị chặn khỏi deliverable cho tới khi provider duel)")
    return errors, warnings


def check_capability_coverage() -> tuple[list, list]:
    errors, warnings = [], []
    caps = (load_yaml(CAPS_PATH).get("capabilities") or {})
    if not caps:
        errors.append("AGENT_CAPABILITIES.yaml không có capabilities")
        return errors, warnings

    covered_entrypoints = set()
    for name, cfg in caps.items():
        entry = str(cfg.get("entrypoint") or "")
        if not entry:
            errors.append(f"Capability {name}: thiếu entrypoint")
            continue
        covered_entrypoints.add(entry)
        if not (ROOT / entry).is_file():
            errors.append(f"Capability {name}: entrypoint không tồn tại: {entry}")

    # CLI DISPATCH targets tồn tại
    cli_commands = set()
    if CLI_PATH.is_file():
        src = CLI_PATH.read_text(encoding="utf-8")
        m = re.search(r"DISPATCH\s*=\s*\{(.*?)\n\}", src, re.S)
        dispatch_block = m.group(1) if m else ""
        cli_commands = set(re.findall(r'"([\w-]+)"\s*:', dispatch_block))
        # mọi passthrough script trong DISPATCH phải tồn tại
        for script in set(re.findall(r'"(scripts/[^"]+\.py)"', dispatch_block)):
            if not (ROOT / script).is_file():
                errors.append(f"CLI passthrough tới file không tồn tại: {script}")
        # lệnh ingest map
        for script in set(re.findall(r'"(packs/[^"]+\.py)"', src)):
            if not (ROOT / script).is_file():
                errors.append(f"CLI ingest map tới file không tồn tại: {script}")
    else:
        errors.append("Thiếu src/product_os/cli.py")

    # Mọi scripts/*.py top-level phải được cover
    scripts_dir = ROOT / "scripts"
    for f in sorted(scripts_dir.glob("*.py")):
        rel = f"scripts/{f.name}"
        if rel in covered_entrypoints:
            continue
        if any(f.name.startswith(p) for p in NON_CAPABILITY_PATTERNS):
            continue
        # Có được CLI dispatch nhắc tới không?
        if rel in dispatch_scripts(dispatch_block if CLI_PATH.is_file() else ""):
            continue
        errors.append(f"Script chưa có capability entry: {rel}")

    return errors, warnings


def dispatch_scripts(block: str) -> set:
    return set(re.findall(r'"(scripts/[^"]+\.py)"', block))


def check_approval_rights() -> tuple[list, list]:
    errors, warnings = [], []
    caps = (load_yaml(CAPS_PATH).get("capabilities") or {})

    for name, cfg in caps.items():
        entry = str(cfg.get("entrypoint") or "")
        ro = bool(cfg.get("read_only"))
        appr = bool(cfg.get("requires_approval"))
        ext = bool(cfg.get("external_write"))

        if ext and not appr:
            errors.append(f"{name}: external_write=true nhưng requires_approval=false")
        if entry in MUTATING_ENTRYPOINTS and not appr:
            errors.append(f"{name}: entrypoint mutating {entry} thiếu requires_approval=true")
        if ro and appr:
            warnings.append(f"{name}: read_only=true nhưng requires_approval=true "
                            f"(approval trên read là noise)")

    safety = load_yaml(SAFETY_PATH)
    mutating = (safety.get("defaults") or {}).get("mutating_actions")
    if not mutating:
        errors.append("AGENT_SAFETY_CONTRACT.yaml thiếu defaults.mutating_actions")

    return errors, warnings


def check_eval_contract_tasks() -> tuple[list, list]:
    errors, warnings = [], []
    data = load_yaml(CONTRACT_TASKS_PATH)
    tasks = data.get("tasks") or []
    if len(tasks) < 10:
        errors.append(f"contract_tasks.yaml chỉ có {len(tasks)} task, cần >= 10")

    caps = (load_yaml(CAPS_PATH).get("capabilities") or {})
    cli_src = CLI_PATH.read_text(encoding="utf-8") if CLI_PATH.is_file() else ""
    dispatch_block = ""
    m = re.search(r"DISPATCH\s*=\s*\{(.*?)\n\}", cli_src, re.S)
    if m:
        dispatch_block = m.group(1)
    cli_commands = set(re.findall(r'"([\w-]+)"\s*:', dispatch_block))

    seen = set()
    resolved = 0
    for t in tasks:
        tid = str(t.get("id") or "?")
        exp = t.get("expected") or {}
        kind, target = exp.get("kind"), str(exp.get("target") or "")
        if tid in seen:
            errors.append(f"Task id trùng: {tid}")
        seen.add(tid)
        if kind not in ("capability", "script", "cli", "skill", "file"):
            errors.append(f"{tid}: expected.kind '{kind}' không hợp lệ")
            continue
        if kind == "capability":
            ok = target in caps
        elif kind == "script" or kind == "file":
            ok = (ROOT / target).exists()
        elif kind == "cli":
            ok = target in cli_commands
        else:  # skill
            ok = (ROOT / target / "SKILL.md").is_file()
        if ok:
            resolved += 1
        else:
            errors.append(f"{tid}: expected target không resolve được: {kind}:{target}")

    warnings.append(f"contract eval: {resolved}/{len(tasks)} task resolve OK")
    return errors, warnings


def _mcp_tool_functions(path: Path) -> dict[str, bool]:
    """AST scan mcp_server.py -> {tool_name: có _require_write_approval decorator}.

    Tái dùng logic nhận diện @mcp.tool() của preflight để một nguồn truth.
    """
    import ast
    try:
        from product_os.preflight import _mcp_tool_names  # noqa: F401 - cùng logic
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, ImportError):
        return {}
    out: dict[str, bool] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        is_tool = False
        gated = False
        for dec in node.decorator_list:
            target = dec.func if isinstance(dec, ast.Call) else dec
            if isinstance(target, ast.Attribute) and target.attr == "tool":
                is_tool = True
            elif isinstance(target, ast.Name) and target.id == "_require_write_approval":
                gated = True
        if is_tool:
            out[node.name] = gated
    return out


def check_mcp_tools_registry() -> tuple[list, list]:
    """AGENT_MCP_TOOLS.yaml phải phủ exact set MCP tool trong code.

    - Mọi @mcp.tool() phải có entry (tier + requires_approval).
    - Mọi entry phải tồn tại trong code (không thừa).
    - requires_approval=true bắt buộc function có decorator
      _require_write_approval, nếu không approval chỉ là lời nói.
    """
    errors, warnings = [], []
    registry = load_yaml(MCP_TOOLS_PATH).get("tools") or {}
    if not registry:
        errors.append("AGENT_MCP_TOOLS.yaml thiếu/không có tools")
        return errors, warnings
    if not MCP_SERVER_PATH.is_file():
        errors.append("Thiếu src/product_os/mcp_server.py")
        return errors, warnings

    code_tools = _mcp_tool_functions(MCP_SERVER_PATH)
    if not code_tools:
        errors.append("Không parse được MCP tool nào từ mcp_server.py")
        return errors, warnings

    valid_tiers = {"read", "write", "external"}
    for name, cfg in registry.items():
        if name not in code_tools:
            errors.append(f"Registry có tool không tồn tại trong code: {name}")
            continue
        tier = str((cfg or {}).get("tier") or "")
        if tier not in valid_tiers:
            errors.append(f"{name}: tier '{tier}' không hợp lệ (read|write|external)")
        if (cfg or {}).get("requires_approval") and not code_tools[name]:
            errors.append(
                f"{name}: requires_approval=true nhưng thiếu decorator "
                "_require_write_approval trong mcp_server.py"
            )
    for name in code_tools:
        if name not in registry:
            errors.append(f"MCP tool chưa có entry trong AGENT_MCP_TOOLS.yaml: {name}")

    # Heading count trong FAST_ROUTING_INDEX phải khớp inventory thực tế
    # (subset check trong preflight bỏ sót tool thừa và số header sai).
    if ROUTING_INDEX_PATH.is_file():
        index_text = ROUTING_INDEX_PATH.read_text(encoding="utf-8")
        cli_src = CLI_PATH.read_text(encoding="utf-8") if CLI_PATH.is_file() else ""
        m = re.search(r"DISPATCH\s*=\s*\{(.*?)\n\}", cli_src, re.S)
        cli_count = len(set(re.findall(r'"([\w-]+)"\s*:', m.group(1)))) if m else 0
        for label, actual in (("MCP tools", len(code_tools)), ("CLI commands", cli_count)):
            hm = re.search(rf"##\s*{re.escape(label)}\s*\((\d+)\)", index_text)
            if hm and int(hm.group(1)) != actual:
                errors.append(
                    f"FAST_ROUTING_INDEX heading '{label} ({hm.group(1)})' "
                    f"lệch inventory thực tế ({actual})"
                )

    gated = sum(1 for cfg in registry.values() if (cfg or {}).get("requires_approval"))
    warnings.append(
        f"mcp registry: {len(code_tools)} tool, {gated} tool yêu cầu approval"
    )
    return errors, warnings


def _is_gitignored(path: str) -> bool:
    """True nếu path khớp .gitignore (output generated, không tính broken link).
    Match cả path đầy đủ lẫn basename (routing index hay ghi tên file trần)."""
    import fnmatch
    import subprocess
    candidates = [path, Path(path).name]
    try:
        # check-ignore trả 0 nếu MỘT path bất kỳ bị ignore; kiểm từng
        # candidate để tránh bỏ sót link hỏng vì basename trùng pattern.
        for candidate in candidates:
            r = subprocess.run(["git", "check-ignore", "-q", candidate],
                               cwd=ROOT, capture_output=True)
            if r.returncode == 0:
                return True
    except OSError:
        pass
    gi = ROOT / ".gitignore"
    if gi.is_file():
        pats = [l.strip() for l in gi.read_text(encoding="utf-8").splitlines()
                if l.strip() and not l.startswith("#") and not l.startswith("!")]
        for p in candidates:
            for pat in pats:
                # pattern có thể anchor theo path, basename, hoặc thư mục con
                if fnmatch.fnmatch(p, pat) or fnmatch.fnmatch(Path(p).name, Path(pat).name) \
                        or ("/" in pat and fnmatch.fnmatch(p, "*/" + pat)):
                    return True
    return False


def check_routing_index() -> tuple[list, list]:
    """Mọi path trong backtick của FAST_ROUTING_INDEX phải tồn tại."""
    errors, warnings = [], []
    if not ROUTING_INDEX_PATH.is_file():
        errors.append("Thiếu FAST_ROUTING_INDEX.md")
        return errors, warnings
    text = ROUTING_INDEX_PATH.read_text(encoding="utf-8")
    checked = 0
    for token in re.findall(r"`([^`\n]+)`", text):
        t = token.strip()
        # chỉ check token trông giống path (chứa / hoặc đuôi file rõ ràng)
        if not re.search(r"[/.]", t) or " " in t:
            continue
        if not re.search(r"\.(py|md|yaml|yml|sh|json|sql|toml|txt)$|/$", t):
            continue
        # bỏ query/flag
        t = t.split()[0].rstrip(".,;")
        # bỏ qua file gitignored (output generated: draft, freshness json, reports...)
        if _is_gitignored(t):
            continue
        checked += 1
        if not (ROOT / t).exists():
            errors.append(f"FAST_ROUTING_INDEX trỏ path không tồn tại: {t}")
    warnings.append(f"routing index: đã kiểm {checked} path reference")
    return errors, warnings


def main() -> int:
    ap = argparse.ArgumentParser(description="Kiểm tra agent contracts")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    checks = {
        "pending_routes": check_pending_routes,
        "capability_coverage": check_capability_coverage,
        "approval_rights": check_approval_rights,
        "contract_eval": check_eval_contract_tasks,
        "routing_index": check_routing_index,
        "mcp_tools_registry": check_mcp_tools_registry,
    }
    report = {"checks": {}, "errors": [], "warnings": []}
    for name, fn in checks.items():
        errors, warnings = fn()
        report["checks"][name] = {"errors": errors, "warnings": warnings}
        report["errors"].extend(f"[{name}] {e}" for e in errors)
        report["warnings"].extend(f"[{name}] {w}" for w in warnings)

    report["ok"] = not report["errors"]
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for name in checks:
            c = report["checks"][name]
            status = "FAIL" if c["errors"] else "OK"
            print(f"[{status}] {name}: {len(c['errors'])} errors, {len(c['warnings'])} warnings")
            for e in c["errors"]:
                print(f"    [!] {e}")
            for w in c["warnings"]:
                print(f"    [i] {w}")
        print(f"\nCONTRACTS: {'OK' if report['ok'] else 'FAIL'} "
              f"({len(report['errors'])} errors, {len(report['warnings'])} warnings)")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
