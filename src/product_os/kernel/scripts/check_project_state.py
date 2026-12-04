#!/usr/bin/env python3
"""Kiểm tra trạng thái vòng đời workspace (lifecycle) + template tokens.

Lifecycle states:
  TEMPLATE     - config.yaml còn token {{...}}, chưa instantiate
  CONFIGURED   - config đã điền nhưng chưa có data mart / chưa ingest
  ACTIVE       - dataset_mode=real và có dữ liệu tươi (MAX(date) <= 30 ngày)
  STALE        - dataset_mode=real nhưng dữ liệu mới nhất quá 30 ngày
  SAMPLE       - dataset_mode=sample (demo, cấm kết luận kinh doanh)

Exit code:
  0 = đã instantiate (CONFIGURED/ACTIVE/STALE/SAMPLE đều exit 0,
      state in ra stdout để caller đọc)
  2 = còn token template
  1 = lỗi đọc file

Usage:
    ./.venv/bin/python scripts/check_project_state.py [--json]
"""

import argparse
import json
import re
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
ROOT = WS_ROOT
CONFIG_PATH = ROOT / "config.yaml"
DB_PATH = ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
TOKEN_RE = re.compile(r"\{\{[A-Z0-9_]+\}\}")
STALE_DAYS = 30


def detect_lifecycle() -> dict:
    """Suy ra lifecycle state từ config + data mart. Không ghi gì."""
    info = {"state": "UNKNOWN", "reasons": []}
    if not CONFIG_PATH.is_file():
        info["reasons"].append("thiếu config.yaml")
        return info
    text = CONFIG_PATH.read_text(encoding="utf-8")
    if TOKEN_RE.search(text):
        info["state"] = "TEMPLATE"
        return info

    info["state"] = "CONFIGURED"
    if not DB_PATH.is_file():
        info["reasons"].append("chưa có analytics.sqlite - chạy product-os setup")
        return info
    try:
        conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    except sqlite3.Error as e:
        info["reasons"].append(f"DB không đọc được: {e}")
        return info
    try:
        mode = conn.execute(
            "SELECT value FROM meta WHERE key='dataset_mode'").fetchone()
        mode = mode[0] if mode else "empty"
        info["dataset_mode"] = mode
        if mode == "sample":
            info["state"] = "SAMPLE"
            info["reasons"].append("dataset_mode=sample - dữ liệu giả lập")
            return info
        if mode != "real":
            info["reasons"].append(f"dataset_mode={mode} - chưa ingest data thật")
            return info

        # real: kiểm tra có fact rows + độ tươi
        latest = None
        for table, col in (("fact_funnel_daily", "date"),
                           ("fact_search_daily", "date"),
                           ("fact_ads_daily", "date"),
                           ("fact_commerce_daily", "date")):
            try:
                row = conn.execute(
                    f"SELECT MAX({col}) FROM {table}").fetchone()
                if row and row[0] and (latest is None or row[0] > latest):
                    latest = row[0]
            except sqlite3.Error:
                continue
        if not latest:
            info["reasons"].append("dataset_mode=real nhưng chưa có fact rows")
            return info
        info["latest_data_date"] = latest
        try:
            age = (date.today() - datetime.strptime(
                str(latest)[:10], "%Y-%m-%d").date()).days
        except ValueError:
            age = 0
        info["data_age_days"] = age
        if age > STALE_DAYS:
            info["state"] = "STALE"
            info["reasons"].append(
                f"dữ liệu mới nhất {latest} ({age} ngày) > {STALE_DAYS}d")
        else:
            info["state"] = "ACTIVE"
    finally:
        conn.close()
    return info


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="In lifecycle dạng JSON")
    args = ap.parse_args()

    if not CONFIG_PATH.is_file():
        print(f"[!] Không thấy {CONFIG_PATH}")
        return 1

    text = CONFIG_PATH.read_text(encoding="utf-8")
    tokens = sorted(set(TOKEN_RE.findall(text)))

    if tokens:
        print(f"[TEMPLATE] config.yaml còn {len(tokens)} token chưa điền:")
        for token in tokens:
            print(f"  - {token}")
        print("[!] Chưa instantiate. Không dùng config này để phân tích như dự án thật.")
        print("    Chạy: ./.venv/bin/python scripts/init_project.py")
        return 2

    lc = detect_lifecycle()
    if args.json:
        print(json.dumps(lc, ensure_ascii=False, indent=2))
        return 0

    print(f"[LIFECYCLE] {lc['state']}"
          + (f" (dataset_mode={lc['dataset_mode']})" if lc.get("dataset_mode") else ""))
    for r in lc.get("reasons", []):
        print(f"    - {r}")
    if lc["state"] == "CONFIGURED":
        print("    -> Bước tiếp: product-os setup rồi intake/ingest")
    elif lc["state"] == "SAMPLE":
        print("    -> CẤM kết luận kinh doanh; nạp data thật qua adapter")
    elif lc["state"] == "STALE":
        print("    -> Chạy lại ingest định kỳ (product-os loop --ingest)")
    print("[INSTANTIATED] config.yaml không còn token template.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
