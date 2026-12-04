#!/usr/bin/env python3
"""
BUILD DASHBOARD - sinh dashboard.html self-contained cho Product OS.

Đọc trực tiếp (không cần server, không CDN, không API):
  - config.yaml                  : project profile, data sources, pipeline
  - 07_ANALYTICS/data/analytics.sqlite : funnel, search, commerce, decisions
  - 00_HARNESS_CORE/knowledge_registry.yaml + knowledge_freshness.json
  - packs/web-analytics/ga4_event_map.yaml : features + funnel steps
  - 08_DECISION_LOG/initiatives.json      : RICE ranking (nếu có)

Output: dashboard.html ở repo root - mở trực tiếp bằng browser.
Chạy lại script sau mỗi lần ingest/cập nhật để refresh số liệu.

Logic lõi nằm trong scripts/lib/: dashboard_data.py (collect),
dashboard_render.py (HTML sections). File này giữ CLI + paths.

Usage:
    ./.venv/bin/python scripts/build_dashboard.py
    ./.venv/bin/python scripts/build_dashboard.py --out bao-cao.html
"""

import argparse
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("[!] Thiếu pyyaml. Chạy ./setup.sh trước.")
    sys.exit(1)

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
_s.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
from dashboard_data import collect, load_json, load_yaml  # noqa: E402
from dashboard_render import build  # noqa: E402
REPO_ROOT = WS_ROOT
CONFIG_PATH = REPO_ROOT / "config.yaml"
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
KNOW_FRESHNESS = REPO_ROOT / "00_HARNESS_CORE" / "knowledge_freshness.json"
DEFAULT_OUT = REPO_ROOT / "dashboard.html"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build static Product OS dashboard")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="Đường dẫn file HTML đầu ra")
    args = parser.parse_args()

    cfg = load_yaml(CONFIG_PATH) or {}
    data = collect(cfg, DB_PATH)

    # knowledge freshness generated_at cho hiển thị
    fresh = load_json(KNOW_FRESHNESS) or {}
    data["knowledge"]["freshness_generated"] = fresh.get("generated_at", "-")

    html_out = build(cfg, data)
    out = Path(args.out)
    out.write_text(html_out, encoding="utf-8")
    print(f"[+] Dashboard: {out} ({len(html_out)//1024} KB)")
    print("    -> Mở bằng browser: file://" + str(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
