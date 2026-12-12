"""product-os: CLI cho Product OS workspace.

Mô hình sử dụng:
  1. `product-os init`        - clone template repo vào ./product-os (trong codebase đích)
  2. `product-os setup`       - tạo .venv + cài deps + init DB trong workspace
  3. `product-os intake`      - chạy init_project.py hỏi thông tin dự án
  4. `product-os <lệnh>`      - ingest/dashboard/query/decide/verify...

Workspace root resolve theo thứ tự: --root > $PRODUCT_OS_ROOT > ./product-os > .
Mọi args sau subcommand được truyền nguyên vẹn cho script tương ứng.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .init_workspace import scaffold_workspace
from .workspace import KERNEL_ROOT, find_workspace

DEFAULT_REPO = os.environ.get(
    "PRODUCT_OS_REPO", "https://github.com/vanhien26/product-os.git")


def run_script(ws: Path, rel: str, args: list) -> int:
    script = ws / rel
    if not script.is_file():
        script = KERNEL_ROOT / rel
    if not script.is_file():
        print(f"[!] Không thấy script: {rel}")
        return 1
    env = dict(os.environ, PRODUCT_OS_WORKSPACE=str(ws))
    return subprocess.call([sys.executable, str(script), *args], cwd=ws, env=env)


def run_bash(ws: Path, rel: str) -> int:
    script = ws / rel
    if not script.is_file():
        script = KERNEL_ROOT / rel
    if not script.is_file():
        print(f"[!] Không thấy {script}")
        return 1
    env = dict(os.environ, PRODUCT_OS_WORKSPACE=str(ws))
    return subprocess.call(["bash", str(script)], cwd=ws, env=env)


def _no_workspace() -> int:
    print("[!] Không tìm thấy Product OS workspace.")
    print("    Chạy trong thư mục chứa ./product-os hoặc repo đã instantiate,")
    print("    hoặc truyền --root <đường_dẫn> / set PRODUCT_OS_ROOT.")
    print("    Chưa có workspace? Chạy: product-os init --repo <git-url>")
    return 1


def ws_or_fail(root: str) -> Optional[Path]:
    ws = find_workspace(root)
    if not ws:
        _no_workspace()
    return ws


# ------------------------------------------------------------------ commands

def cmd_init(rest: list) -> int:
    p = argparse.ArgumentParser(prog="product-os init")
    p.add_argument("--repo", default="", help="Git URL template - clone full repo (legacy/self-host)")
    p.add_argument("--ref", default="", help="Branch/tag/ref cụ thể (chỉ với --repo)")
    p.add_argument("--dir", default=".product-os", help="Thư mục workspace (mặc định ./.product-os)")
    p.add_argument(
        "--mode",
        choices=("auto", "copy", "symlink"),
        default="auto",
        help="auto (mặc định: copy nếu chạy từ uvx/cache tạm, ngược lại symlink), copy, hoặc symlink",
    )
    args = p.parse_args(rest)

    target = Path(args.dir).expanduser().resolve()
    if (target / "config.yaml").exists():
        print(f"[!] {target} đã là workspace. Dùng `product-os intake` để cấu hình.")
        return 1

    repo = args.repo or os.environ.get("PRODUCT_OS_REPO", "")
    if repo:
        if "YOUR_ORG" in repo:
            print("[!] Repo URL chưa hợp lệ. Truyền --repo <git-url>.")
            return 1
        target.parent.mkdir(parents=True, exist_ok=True)
        print(f"[*] Clone template: {repo} -> {target}")
        rc = subprocess.call(["git", "clone", "--depth", "1", repo, str(target)])
        if rc != 0:
            print("[!] Clone thất bại. Kiểm tra URL/network.")
            return rc
        if args.ref:
            subprocess.call(["git", "-C", str(target), "fetch", "--depth", "1",
                             "origin", args.ref])
            subprocess.call(["git", "-C", str(target), "checkout", "FETCH_HEAD"])
        print(f"[+] Workspace sẵn sàng: {target}")
        print("    Tiếp theo: product-os setup && product-os intake")
        return 0

    # Mặc định: scaffold .product-os/ mỏng, kernel nằm trong package đã cài.
    print(f"[*] Tạo Product OS workspace: {target}")
    copy_flag = None if args.mode == "auto" else (args.mode == "copy")
    scaffold_workspace(target, copy=copy_flag)
    print(f"[+] Workspace sẵn sàng: {target}")
    print("    Tiếp theo: product-os intake && product-os setup")
    return 0


def cmd_setup(root: str, rest: list) -> int:
    ws = ws_or_fail(root)
    if not ws:
        return 1
    setup = ws / "setup.sh"
    if setup.is_file():
        return run_bash(ws, "setup.sh")
    # Workspace mỏng (.product-os): chỉ cần init data mart.
    return run_script(ws, "07_ANALYTICS/init_db.py", rest)


def cmd_intake(root: str, rest: list) -> int:
    ws = ws_or_fail(root)
    return run_script(ws, "scripts/init_project.py", rest) if ws else 1


INGEST_SCRIPTS = {
    "ga4": "packs/web-analytics/ingest_ga4_api.py",
    "gsc": "packs/web-analytics/ingest_gsc_api.py",
    "gsc-inspect": "packs/web-analytics/ingest_gsc_inspect.py",
    "gtm": "packs/web-analytics/ingest_gtm_export.py",
    "ga4-csv": "packs/web-analytics/ingest_ga4_csv.py",
    "gsc-csv": "packs/web-analytics/ingest_gsc_csv.py",
    "ai-citations-csv": "packs/web-analytics/ingest_ai_citations_csv.py",
    "meta-ads": "packs/meta-ads/ingest_meta_ads_api.py",
    "meta-ads-csv": "packs/meta-ads/ingest_meta_ads_csv.py",
    "google-ads": "packs/google-ads/ingest_google_ads_api.py",
    "google-ads-csv": "packs/google-ads/ingest_google_ads_csv.py",
    "commerce-csv": "packs/backend-mcp/ingest_commerce_csv.py",
    "backlinks-csv": "packs/seo-intelligence/ingest_backlinks_csv.py",
    "keywords-csv": "packs/seo-intelligence/ingest_keywords_csv.py",
    "serp-csv": "packs/seo-intelligence/ingest_serp_csv.py",
}


def cmd_notify_indexnow(root: str, rest: list) -> int:
    """Ping IndexNow với URL mới/sửa (Bing + AI search ecosystem)."""
    ws = ws_or_fail(root)
    if not ws:
        return 1
    return run_script(ws, "scripts/notify_indexnow.py", rest)


def cmd_ingest(root: str, rest: list) -> int:
    ws = ws_or_fail(root)
    if not ws:
        return 1
    if not rest:
        print(f"[!] Thiếu nguồn. Chọn: {', '.join(INGEST_SCRIPTS)}")
        return 1
    source, args = rest[0], rest[1:]
    script = INGEST_SCRIPTS.get(source)
    if not script:
        print(f"[!] Nguồn '{source}' không hợp lệ. Chọn: {', '.join(INGEST_SCRIPTS)}")
        return 1
    if source in ("ga4-csv", "gsc-csv", "ai-citations-csv", "meta-ads-csv", "google-ads-csv", "commerce-csv",
                  "backlinks-csv", "keywords-csv", "serp-csv") and not args:
        print(f"[!] Cần truyền đường dẫn file CSV: product-os ingest {source} <file.csv>")
        return 1
    return run_script(ws, script, args)


def cmd_dashboard(root: str, rest: list) -> int:
    ws = ws_or_fail(root)
    return run_script(ws, "scripts/build_dashboard.py", rest) if ws else 1


def cmd_projects(root: str, rest: list) -> int:
    """Liệt kê portfolio: không cần workspace hiện tại, thư mục gốc chứa các dự án con."""
    script = KERNEL_ROOT / "scripts" / "projects.py"
    if not script.is_file():
        print(f"[!] Không thấy script: {script}")
        return 1
    cwd = Path(root).expanduser().resolve() if root else Path.cwd()
    return subprocess.call([sys.executable, str(script), *rest], cwd=cwd)


def cmd_passthrough(root: str, script_rel: str, rest: list) -> int:
    ws = ws_or_fail(root)
    return run_script(ws, script_rel, rest) if ws else 1


def cmd_doctor(root: str, rest: list) -> int:
    ws = ws_or_fail(root)
    if not ws:
        return 1
    print(f"[*] Workspace: {ws}")
    rc = run_script(ws, "scripts/check_project_state.py", rest)
    print("\n[*] Biến môi trường credentials:")
    for var in ("GA4_PROPERTY_ID", "GA4_CREDENTIALS_PATH", "GSC_SITE_URL",
                "GSC_CREDENTIALS_PATH", "GTM_CONTAINER_ID",
                "GOOGLE_ADS_CUSTOMER_ID", "GOOGLE_ADS_LOGIN_CUSTOMER_ID",
                "GOOGLE_APPLICATION_CREDENTIALS"):
        val = os.environ.get(var)
        print(f"    {var:<24}: {'đã set' if val else 'chưa set'}")
    try:
        import yaml
        cfg = yaml.safe_load((ws / "config.yaml").read_text(encoding="utf-8")) or {}
        goal = ((cfg.get("metrics") or {}).get("ai_visibility") or {}).get("goal_enabled")
        sources = cfg.get("data_sources") or {}
        bing = (sources.get("bing_webmaster") or {}).get("site_verified") is True
        clarity = (sources.get("clarity") or {}).get("ai_visibility_domain_verified") is True
        if goal is True:
            print("\n[*] AI citation readiness (theo khai báo config):")
            print(f"    Bing Webmaster Tools: {'site đã xác minh' if bing else 'chưa xác minh'}")
            print(f"    Clarity AI Visibility: {'domain đã xác minh' if clarity else 'chưa xác minh'}")
            if not (bing or clarity):
                print("    [!] Thiếu nguồn AI citation; không diễn giải là 0 citations.")
    except (OSError, ValueError, ImportError):
        print("[!] Không đọc được trạng thái AI citation từ config.yaml")
    return rc


def cmd_context(root: str, rest: list) -> int:
    """In JSON ngữ cảnh khởi động gọn cho Agent."""
    import json
    from .workspace import collect_session_context
    ws = ws_or_fail(root)
    if not ws:
        return 1
    print(json.dumps(collect_session_context(ws), ensure_ascii=False, indent=2))
    return 0


def cmd_mcp(root: str, rest: list) -> int:
    """Chạy MCP server stdio trong workspace."""
    ws = ws_or_fail(root)
    if not ws:
        return 1
    env = dict(os.environ)
    env["PRODUCT_OS_ROOT"] = str(ws)
    return subprocess.call(
        [sys.executable, "-m", "product_os.mcp_server"],
        cwd=ws, env=env)


def cmd_ui(root: str, rest: list) -> int:
    """Chạy Local Web UI tương tác cho Product OS workspace."""
    p = argparse.ArgumentParser(prog="product-os ui")
    p.add_argument("--host", default="127.0.0.1", help="Host bind (mặc định 127.0.0.1)")
    p.add_argument("--port", type=int, default=8765, help="Port HTTP (mặc định 8765)")
    p.add_argument("--no-open", action="store_true", help="Không tự mở trình duyệt")
    p.add_argument("--allow-remote", action="store_true",
                   help="Cho phép bind non-loopback (0.0.0.0/LAN) - token auth vẫn bắt buộc")
    args = p.parse_args(rest)

    ws = ws_or_fail(root)
    if not ws:
        return 1
    from .ui_server import serve
    return serve(ws, host=args.host, port=args.port, open_browser=not args.no_open,
                 allow_remote=args.allow_remote)


DISPATCH = {
    "init": lambda root, rest: cmd_init(rest),
    "setup": cmd_setup,
    "probe": lambda root, rest: cmd_passthrough(root, "scripts/probe_host_repo.py", rest),
    "intake": cmd_intake,
    "scan": lambda root, rest: cmd_passthrough(root, "scripts/scan_web.py", rest),
    "cwv": lambda root, rest: cmd_passthrough(root, "scripts/check_cwv.py", rest),
    "loop": lambda root, rest: cmd_passthrough(root, "scripts/loop.py", rest),
    "review-web": lambda root, rest: cmd_passthrough(root, "scripts/build_web_review.py", rest),
    "ingest": cmd_ingest,
    "dashboard": cmd_dashboard,
    "query": lambda root, rest: cmd_passthrough(root, "scripts/query_analytics.py", rest),
    "seo-impact": lambda root, rest: cmd_passthrough(root, "scripts/seo_impact_report.py", rest),
    "decide": lambda root, rest: cmd_passthrough(root, "scripts/track_decisions.py", rest),
    "prioritize": lambda root, rest: cmd_passthrough(root, "scripts/prioritize_initiatives.py", rest),
    "verify": lambda root, rest: (lambda ws: run_bash(ws, "scripts/verify.sh") if ws else 1)(ws_or_fail(root)),
    "doctor": cmd_doctor,
    "first-report": lambda root, rest: cmd_passthrough(root, "scripts/workflow.py", ["first-report", *rest]),
    "health": lambda root, rest: cmd_passthrough(root, "scripts/workflow.py", ["health", *rest]),
    "actions": lambda root, rest: cmd_passthrough(root, "scripts/workflow.py", ["actions", *rest]),
    "knowledge-check": lambda root, rest: cmd_passthrough(
        root, "scripts/check_knowledge_freshness.py", rest),
    "secrets": lambda root, rest: cmd_passthrough(root, "scripts/lib/secrets_vault.py", rest),
    "context": cmd_context,
    "agent-check": lambda root, rest: cmd_passthrough(root, "scripts/agent_check.py", rest),
    "daily-check": lambda root, rest: cmd_passthrough(root, "scripts/daily_check.py", rest),
    "approvals": lambda root, rest: cmd_passthrough(root, "scripts/approvals.py", rest),
    "projects": cmd_projects,
    "changes": lambda root, rest: cmd_passthrough(root, "scripts/changes.py", rest),
    "eval-routes": lambda root, rest: cmd_passthrough(root, "scripts/eval_routes.py", rest),
    "mcp": lambda root, rest: cmd_mcp(root, rest),
    "notify-indexnow": cmd_notify_indexnow,
    "ui": cmd_ui,
}

USAGE = """product-os - Product OS CLI

  init [--dir .product-os] [--repo URL]        Tạo .product-os/ workspace (kernel từ package)
  setup                                        Tạo .venv + deps + init DB
  probe [--target DIR] [--json]                Quét repo chủ nhận diện stack & SDK đo lường
  intake [args]                                Hỏi thông tin dự án -> config.yaml
  scan [--url URL] [--max-pages N]            Quét website và xuất báo cáo lỗi
  cwv [--url URL|--from-scan|--from-gsc]      Core Web Vitals qua PageSpeed Insights (cần PSI_API_KEY)
  loop [--ingest|--inspect N|--audit|--knowledge|--cwv|--dashboard|--all]  Chạy 1 chu kỳ Operating Loop
  review-web [args]                            Tạo lại review từ scan và GSC hiện có
  ingest <ga4|gsc|gsc-inspect|gtm|ga4-csv|gsc-csv|ai-citations-csv|meta-ads|meta-ads-csv|google-ads|google-ads-csv|commerce-csv|backlinks-csv|keywords-csv|serp-csv> [args]  Nạp dữ liệu
  notify-indexnow --host H --key K <--urls|--url-file|--from-scan> [--dry-run]  Ping IndexNow (Bing/AI search)
  dashboard [args]                             Sinh dashboard.html
  query [args]                                 Truy vấn data mart
  seo-impact [--limit N|--json]                Báo cáo SEO impact gắn business outcome
  decide [args]                                Decision log (track_decisions.py)
  prioritize [args]                            Xếp hạng initiatives RICE
  verify                                       Smoke test kernel
  doctor                                       Trạng thái workspace + env credentials
  first-report                                 Hướng dẫn từ cài đặt đến báo cáo đầu tiên
  health                                       Kiểm tra độ sẵn sàng từng nguồn dữ liệu
  actions [--scan PATH] [--out PATH]           Tạo hàng đợi hành động từ scan JSON
  knowledge-check [args]                       Kiểm tra độ mới tri thức
  secrets <set|list|delete> [key]              Quản lý vault mã hóa credentials
  context                                      In JSON ngữ cảnh khởi động gọn cho Agent
  agent-check [--json|--report|--strict]       Preflight các cổng trước khi phân tích
  daily-check [--days N] [--json]              Vận hành đầu ngày: Web/Search + Ads + quyết định + approval (read-only)
  approvals list|approve|reject ...            Hàng đợi phê duyệt của người thật (ngoài MCP của agent)
  projects [--dir DIR] [--json]                Portfolio nhiều dự án: dataset, quyết định, Knowledge Base từng dự án
  changes propose|list|preview|apply|rollback  Mặt phẳng thực thi thay đổi ads có duyệt và rollback (dry-run mặc định)
  eval-routes [--check|--json]                 Kiểm tra golden set và scorecard route LLM
  mcp                                          Chạy MCP server (stdio) - agent "Product OS"
  ui [--port 8765] [--no-open]                 Mở Local Web UI tương tác (Memory, Insights, Decisions)

Global: --root <dir> đặt ở bất kỳ đâu (hoặc env PRODUCT_OS_ROOT).
Mọi args sau subcommand truyền nguyên vẹn cho script workspace.
"""


def main() -> int:
    argv = sys.argv[1:]
    root = ""
    if "--root" in argv:
        i = argv.index("--root")
        if i + 1 >= len(argv):
            print("[!] --root cần giá trị")
            return 2
        root = argv[i + 1]
        del argv[i:i + 2]
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0 if argv else 2
    cmd, rest = argv[0], argv[1:]
    handler = DISPATCH.get(cmd)
    if not handler:
        print(f"[!] Lệnh không biết: {cmd}\n")
        print(USAGE)
        return 2
    return handler(root, rest)


if __name__ == "__main__":
    sys.exit(main())
