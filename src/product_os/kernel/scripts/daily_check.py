#!/usr/bin/env python3
"""Daily ops check: tổng hợp Web/Search + Ads + quyết định quá hạn + approval chờ duyệt.

Chạy:
    ./.venv/bin/python scripts/daily_check.py [--days 7] [--json]

Chỉ đọc Data Mart (BYOD read-only): không ghi vào tài khoản ads hay nền tảng ngoài.
Muốn thay đổi ads thật phải qua propose -> người duyệt (product-os approvals) -> áp dụng.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
ROOT = WS_ROOT
sys.path.insert(0, str(ROOT))
from _ws import repo_src_candidates
for _p in repo_src_candidates():
    sys.path.insert(0, str(_p))

from product_os.daily_check import build_daily_check  # noqa: E402
from product_os.workspace import find_workspace  # noqa: E402


def _fmt_pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:+.1f}%"


def render(result: dict) -> str:
    lines = [
        f"DAILY OPS CHECK (kỳ {result.get('window_days')} ngày, neo {result.get('reference_date')})",
        f"dataset: mode={result['dataset']['mode']} last_ingest={result['dataset']['last_ingest_at']}",
        "",
        "ADS theo nguồn:",
    ]
    if not result["ads"]:
        lines.append("  (chưa có dữ liệu ads - ingest Google Ads/Meta Ads trước)")
    for a in result["ads"]:
        lines.append(
            f"  - {a['source']}: spend {a['spend']:,.0f} ({_fmt_pct(a['spend_delta_pct'])}), "
            f"conversions {a['conversions']:,.0f}, CPA {a['cpa']} ({_fmt_pct(a['cpa_delta_pct'])})"
        )
    s = result["search"]
    lines += [
        "",
        f"SEARCH: clicks {s['clicks']:,} ({_fmt_pct(s['clicks_delta_pct'])}), "
        f"impressions {s['impressions']:,}",
    ]
    for kw in s["declining_keywords"]:
        lines.append(f"  - tụt: {kw['keyword']} {kw['clicks_prev']} -> {kw['clicks']}")
    lines += ["", "TÍN HIỆU CẦN XỬ LÝ:"]
    if result["signals"]:
        lines += [f"  - {sig}" for sig in result["signals"]]
    else:
        lines.append("  - Không có tín hiệu lệch trong kỳ.")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Daily ops check đa kênh (read-only)")
    parser.add_argument("--days", type=int, default=7, help="Độ dài kỳ so sánh (mặc định 7)")
    parser.add_argument("--json", action="store_true", help="Chỉ in JSON")
    parser.add_argument("--root", default="", help="Workspace root (mặc định tự tìm)")
    args = parser.parse_args()

    ws = find_workspace(args.root)
    if not ws:
        print("[!] Không tìm thấy Product OS workspace. Set PRODUCT_OS_ROOT hoặc --root.")
        return 2
    db = ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
    result = build_daily_check(db, days=args.days)
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else render(result))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
