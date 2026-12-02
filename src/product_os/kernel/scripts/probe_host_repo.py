#!/usr/bin/env python3
"""
PRODUCT OS - HOST CODEBASE PROBE

Quét nhanh repo dự án chủ (hoặc thư mục chỉ định qua --target) để nhận diện
stack kỹ thuật, SDK đo lường hiện có và gợi ý domain_pack phù hợp cho bước Setup.

Usage:
    ./.venv/bin/python scripts/probe_host_repo.py
    ./.venv/bin/python scripts/probe_host_repo.py --target /path/to/repo --json
"""

import argparse
import json
import re
import sys
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
SKIP_DIRS = {
    ".git", ".venv", "venv", "node_modules", ".next", ".nuxt", "dist", "build",
    "__pycache__", ".pytest_cache", "coverage", "vendor", "product-os",
}

SCAN_EXTS = {
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".py", ".php", ".html", ".vue", ".svelte", ".astro", ".dart",
}

ANALYTICS_PATTERNS = {
    "ga4": [r"gtag\(", r"googletagmanager\.com/gtag/js", r"react-ga4", r"@next/third-parties", r"\bG-[A-Z0-9]{6,12}\b"],
    "gtm": [r"\bGTM-[A-Z0-9]{5,10}\b", r"googletagmanager\.com/gtm\.js"],
    "posthog": [r"posthog-js", r"posthog\.init", r"from posthog import"],
    "mixpanel": [r"mixpanel-browser", r"mixpanel\.init", r"mixpanel\.track"],
    "amplitude": [r"@amplitude/analytics", r"amplitude\.init"],
    "clarity": [r"clarity\.ms/tag", r"@microsoft/clarity"],
    "meta_pixel": [r"connect\.facebook\.net/.*/fbevents\.js", r"fbq\("],
    "google_ads": [r"\bAW-\d{6,12}\b", r"googleadservices\.com", r"googleads\.g\.doubleclick\.net", r"gtag\('config',\s*'AW-"],
}


def default_target() -> Path:
    """Nếu đang nằm trong <host>/product-os thì mặc định quét <host>, ngược lại quét REPO_ROOT."""
    if REPO_ROOT.name in (".product-os", "product-os") and (REPO_ROOT.parent / ".git").exists():
        return REPO_ROOT.parent
    if REPO_ROOT.parent.joinpath("package.json").is_file() or REPO_ROOT.parent.joinpath("pyproject.toml").is_file():
        return REPO_ROOT.parent
    return REPO_ROOT


def _read_text(path: Path, max_bytes: int = 200_000) -> str:
    try:
        if path.stat().st_size > max_bytes:
            return ""
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def detect_stack(target: Path) -> dict:
    """Nhận diện ngôn ngữ, framework và loại dự án từ manifest files."""
    frameworks = []
    project_kind = "unknown"
    manifests = []

    pkg_path = target / "package.json"
    if pkg_path.is_file():
        manifests.append("package.json")
        try:
            pkg = json.loads(_read_text(pkg_path) or "{}")
            deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
            dep_keys = set(deps.keys())
            if "next" in dep_keys:
                frameworks.append("Next.js")
            if "nuxt" in dep_keys:
                frameworks.append("Nuxt")
            if "@sveltejs/kit" in dep_keys:
                frameworks.append("SvelteKit")
            if "astro" in dep_keys:
                frameworks.append("Astro")
            if "react-native" in dep_keys or "expo" in dep_keys:
                frameworks.append("React Native / Expo")
            elif "react" in dep_keys and "Next.js" not in frameworks:
                frameworks.append("React")
            if "vue" in dep_keys and "Nuxt" not in frameworks:
                frameworks.append("Vue")
            if "@nestjs/core" in dep_keys or "express" in dep_keys or "fastify" in dep_keys:
                frameworks.append("Node.js Backend")

            if "React Native / Expo" in frameworks:
                project_kind = "mobile_app"
            elif any(f in frameworks for f in ("Next.js", "Nuxt", "SvelteKit", "Astro", "React", "Vue")):
                project_kind = "web_app"
            elif "Node.js Backend" in frameworks:
                project_kind = "backend_api"
        except json.JSONDecodeError:
            pass

    py_files = [p for p in (target / "pyproject.toml", target / "requirements.txt") if p.is_file()]
    if py_files:
        for p in py_files:
            manifests.append(p.name)
        py_text = "\n".join(_read_text(p).lower() for p in py_files)
        if "fastapi" in py_text:
            frameworks.append("FastAPI")
        if "django" in py_text:
            frameworks.append("Django")
        if "flask" in py_text:
            frameworks.append("Flask")
        if "streamlit" in py_text:
            frameworks.append("Streamlit")
        if project_kind == "unknown" and frameworks:
            project_kind = "web_app" if "Django" in frameworks or "Streamlit" in frameworks else "backend_api"

    if (target / "pubspec.yaml").is_file():
        manifests.append("pubspec.yaml")
        frameworks.append("Flutter")
        if project_kind == "unknown":
            project_kind = "mobile_app"

    if (target / "go.mod").is_file():
        manifests.append("go.mod")
        frameworks.append("Go")
        if project_kind == "unknown":
            project_kind = "backend_api"

    if (target / "wp-content").is_dir() or (target / "wp-config.php").is_file():
        manifests.append("wordpress")
        frameworks.append("WordPress")
        project_kind = "web_app"

    return {
        "manifests": manifests,
        "frameworks": frameworks,
        "project_kind": project_kind,
    }


def detect_analytics(target: Path, max_files: int = 300) -> dict:
    """Quét nhanh các file mã nguồn để tìm SDK đo lường và ID gắn sẵn."""
    found: dict[str, list[str]] = {k: [] for k in ANALYTICS_PATTERNS}
    scanned = 0

    for root_dir in [target]:
        stack = [root_dir]
        while stack and scanned < max_files:
            cur = stack.pop()
            try:
                entries = sorted(cur.iterdir(), key=lambda p: p.name)
            except OSError:
                continue
            for entry in entries:
                if entry.name in SKIP_DIRS or entry.name.startswith(".") and entry.name not in (".env.example",):
                    continue
                if entry.is_dir():
                    stack.append(entry)
                elif entry.is_file() and (entry.suffix in SCAN_EXTS or entry.name == "package.json"):
                    scanned += 1
                    text = _read_text(entry)
                    if not text:
                        continue
                    rel = str(entry.relative_to(target))
                    for tool, patterns in ANALYTICS_PATTERNS.items():
                        for pat in patterns:
                            if re.search(pat, text):
                                if rel not in found[tool]:
                                    found[tool].append(rel)
                                break
                    if scanned >= max_files:
                        break

    detected = {k: v[:5] for k, v in found.items() if v}
    return {"files_scanned": scanned, "sdks": detected}


def recommend_pack(stack: dict, analytics: dict) -> dict:
    """Gợi ý domain_pack và bước tiếp theo dựa trên stack + SDK hiện có."""
    kind = stack["project_kind"]
    sdks = set(analytics["sdks"].keys())

    if kind == "web_app" or "ga4" in sdks or "gtm" in sdks:
        return {
            "recommended_pack": "packs/web-analytics",
            "reason": "Phát hiện dự án web hoặc đã gắn GA4/GTM.",
            "next_step": "Chạy `product-os intake` và chọn domain pack `packs/web-analytics`.",
        }
    if kind in ("mobile_app", "backend_api") or sdks.intersection({"posthog", "mixpanel", "amplitude"}):
        return {
            "recommended_pack": "_template_pack",
            "reason": f"Dự án thuộc nhóm {kind} hoặc dùng product analytics ({', '.join(sorted(sdks)) or 'chưa gắn SDK'}).",
            "next_step": "Sao chép `_template_pack/` thành `packs/<ten-du-an>/` và viết adapter ingest cho SDK đang dùng.",
        }
    return {
        "recommended_pack": "packs/web-analytics",
        "reason": "Chưa nhận diện rõ framework; mặc định dùng baseline web-analytics hoặc tùy biến từ `_template_pack`.",
        "next_step": "Chạy `product-os intake` để khai báo thủ công.",
    }


def probe_repo(target: Path, max_files: int = 300) -> dict:
    """Hàm chính trả về kết quả probe dạng dict."""
    target = target.resolve()
    stack = detect_stack(target)
    analytics = detect_analytics(target, max_files=max_files)
    recommendation = recommend_pack(stack, analytics)
    has_graphify = (target / "graphify-out" / "graph.json").is_file()
    needs_deep_code_map = analytics["files_scanned"] >= max_files and not has_graphify
    return {
        "target": str(target),
        "stack": stack,
        "analytics": analytics,
        "graphify": {
            "has_graph": has_graphify,
            "needs_deep_code_map": needs_deep_code_map,
        },
        "recommendation": recommendation,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe host codebase for Product OS setup")
    parser.add_argument("--target", default="", help="Đường dẫn repo dự án chủ cần quét")
    parser.add_argument("--json", action="store_true", help="Xuất kết quả dạng JSON")
    args = parser.parse_args()

    target = Path(args.target).expanduser() if args.target else default_target()
    if not target.is_dir():
        print(f"[!] Không tìm thấy thư mục: {target}", file=sys.stderr)
        return 1

    result = probe_repo(target)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    st = result["stack"]
    an = result["analytics"]
    rec = result["recommendation"]

    print("=" * 72)
    print(" PRODUCT OS - HOST CODEBASE PROBE")
    print("=" * 72)
    print(f"  Thư mục quét  : {result['target']}")
    print(f"  Loại dự án    : {st['project_kind']}")
    print(f"  Framework     : {', '.join(st['frameworks']) if st['frameworks'] else 'chưa nhận diện'}")
    print(f"  Manifests     : {', '.join(st['manifests']) if st['manifests'] else 'không có'}")
    print(f"  Files đã quét : {an['files_scanned']}")
    if an["sdks"]:
        print("  SDK đo lường phát hiện:")
        for sdk, files in an["sdks"].items():
            print(f"    - {sdk}: {', '.join(files)}")
    else:
        print("  SDK đo lường  : chưa phát hiện snippet GA4/GTM/PostHog/Mixpanel")
    print(f"  Gợi ý pack    : {rec['recommended_pack']} ({rec['reason']})")
    if result["graphify"]["has_graph"]:
        print("  Code map      : Đã có graphify-out/graph.json (dùng `graphify query --budget 1500`)")
    elif result["graphify"]["needs_deep_code_map"]:
        print("  Code map      : Repo lớn (>=300 files); cân nhắc chạy `/graphify` lên repo chủ.")
    print(f"  Bước tiếp     : {rec['next_step']}")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
