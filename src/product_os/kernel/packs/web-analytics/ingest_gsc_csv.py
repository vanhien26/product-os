#!/usr/bin/env python3
"""
INGEST GSC CSV -> fact_search_daily (pack web-analytics).

Input: CSV export từ Google Search Console > Performance > Search results.
Hai format được hỗ trợ (tự detect qua header):

  A. Theo Query:   Date, Query, Clicks, Impressions, CTR, Position
  B. Theo Page:    Date, Page, Query, Clicks, Impressions, CTR, Position

Lưu ý format GSC:
  - Date format: YYYY-MM-DD
  - CTR export thường là phân số thập phân (0.0234), phần trăm kèm ký hiệu
    (2.34%) hoặc phần trăm dạng số (2.34). Script chuẩn hóa tất cả về phần
    trăm (0-100) và ghi meta.gsc_ctr_unit.
  - Position là số thực (thứ hạng trung bình weighted theo impressions).

Sau khi nạp, script set meta.dataset_mode='real' và meta.last_ingest_at.
CSV là nguồn upsert theo (date, keyword, page), không xóa các dòng ngoài file.
Không ingest vào DB sample.

Usage:
    ./.venv/bin/python packs/web-analytics/ingest_gsc_csv.py <file.csv>
"""

import argparse
import csv
import sqlite3
import sys
from pathlib import Path

from _ingest_common import ensure_not_sample, mark_source_real

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"

REQUIRED = {"Date", "Query", "Clicks", "Impressions", "CTR", "Position"}


def norm_ctr(raw: str) -> float:
    """Chuẩn hóa CTR về phần trăm (0-100).

    - Có hậu tố '%' -> đọc trực tiếp phần trăm.
    - Không có hậu tố, giá trị 0-1 -> coi là phân số, nhân 100.
    - Không có hậu tố, giá trị >1 -> coi là phần trăm.
    """
    text = str(raw or 0).strip().replace(",", "")
    if text.endswith("%"):
        return round(float(text[:-1]), 4)
    value = float(text)
    return round(value * 100, 4) if 0 <= value <= 1 else round(value, 4)


def ingest(csv_path: str) -> int:
    if not DB_PATH.exists():
        print("[!] Chưa có DB. Chạy ./setup.sh trước.")
        return 1

    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fields = set(reader.fieldnames or [])
        missing = REQUIRED - fields
        if missing:
            print(f"[!] CSV thiếu cột: {sorted(missing)}")
            print(f"    Header đọc được: {sorted(fields)}")
            return 1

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
        return 1

    conn = sqlite3.connect(DB_PATH)
    if not ensure_not_sample(conn):
        conn.close()
        return 1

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
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('gsc_source', 'csv_export')")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('gsc_ctr_unit', 'percent')")
        mark_source_real(conn, "gsc", adapter="ingest_gsc_csv",
                         date_from=min(r[0] for r in rows),
                         date_to=max(r[0] for r in rows),
                         rows_upserted=len(rows))
    conn.close()

    print(f"[+] Đã ingest {len(rows)} bản ghi GSC từ {csv_path}")
    print(f"    -> fact_search_daily | dataset_mode='real'")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest GSC CSV vào fact_search_daily")
    parser.add_argument("csv_file", help="Đường dẫn CSV export từ GSC")
    args = parser.parse_args()
    sys.exit(ingest(args.csv_file))
