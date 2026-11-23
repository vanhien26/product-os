#!/usr/bin/env python3
"""
INGEST GSC CSV -> fact_search_daily (pack web-analytics).

Input: CSV export từ Google Search Console > Performance > Search results.
Hai format được hỗ trợ (tự detect qua header):

  A. Theo Query:   Date, Query, Clicks, Impressions, CTR, Position
  B. Theo Page:    Date, Page, Query, Clicks, Impressions, CTR, Position

Lưu ý format GSC:
  - Date format: YYYY-MM-DD
  - CTR export thường là phân số thập phân (0.0234) hoặc phần trăm (2.34) -
    script tự chuẩn hóa về phần trăm (0-100) và ghi meta.gsc_ctr_unit.
  - Position là số thực (thứ hạng trung bình weighted theo impressions).

Sau khi nạp, script set meta.dataset_mode='real' và meta.last_ingest_at.

Usage:
    ./.venv/bin/python packs/web-analytics/ingest_gsc_csv.py <file.csv>
"""

import argparse
import csv
import sqlite3
import sys
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"

REQUIRED = {"Date", "Query", "Clicks", "Impressions", "CTR", "Position"}


def norm_ctr(raw: str) -> float:
    """Chuẩn hóa CTR về phần trăm (0-100). GSC đôi khi export phân số <1."""
    v = float(raw)
    return round(v * 100, 4) if 0 <= v <= 1 else round(v, 4)


def ingest(csv_path: str) -> int:
    if not DB_PATH.exists():
        print("[!] Chưa có DB. Chạy ./setup.sh trước.")
        sys.exit(1)

    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fields = set(reader.fieldnames or [])
        missing = REQUIRED - fields
        if missing:
            print(f"[!] CSV thiếu cột: {sorted(missing)}")
            print(f"    Header đọc được: {sorted(fields)}")
            sys.exit(1)

        has_page = "Page" in fields
        rows = []
        for r in reader:
            try:
                rows.append((
                    r["Date"].strip(),
                    r["Query"].strip(),
                    int(float(r["Clicks"] or 0)),
                    int(float(r["Impressions"] or 0)),
                    norm_ctr(r["CTR"] or 0),
                    float(r["Position"] or 0),
                    r.get("Page", "").strip() if has_page else "",
                ))
            except (ValueError, KeyError) as e:
                print(f"[!] Bỏ qua dòng lỗi: {e} | {r}")

    if not rows:
        print("[!] Không có dòng dữ liệu hợp lệ.")
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)
    with conn:
        conn.executemany(
            "INSERT OR REPLACE INTO fact_search_daily "
            "(date, keyword, clicks, impressions, ctr, position, page) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('dataset_mode', 'real')")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('last_ingest_at', datetime('now'))")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('gsc_ctr_unit', 'percent')")
    conn.close()

    print(f"[+] Đã ingest {len(rows)} bản ghi GSC từ {csv_path}")
    print(f"    -> fact_search_daily | dataset_mode='real'")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest GSC CSV vào fact_search_daily")
    parser.add_argument("csv_file", help="Đường dẫn CSV export từ GSC")
    args = parser.parse_args()
    sys.exit(ingest(args.csv_file))
