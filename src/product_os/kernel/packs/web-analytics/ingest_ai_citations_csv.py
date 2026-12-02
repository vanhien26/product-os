#!/usr/bin/env python3
"""Import a normalized citation CSV from Bing AI Performance or Clarity AI Visibility."""

import argparse
import csv
import sqlite3
import sys
from datetime import date
from pathlib import Path

from _ingest_common import ensure_not_sample

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _ws import WS_ROOT
ROOT = WS_ROOT
DB_PATH = ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
FIELDS = {"source", "period_start", "period_end", "report_view", "page", "grounding_query", "citations"}
SOURCES = {"bing_ai_performance", "clarity_ai_visibility"}


def parse_row(row):
    source = row["source"].strip()
    view = row["report_view"].strip()
    start = date.fromisoformat(row["period_start"].strip())
    end = date.fromisoformat(row["period_end"].strip())
    page = row["page"].strip()
    query = row["grounding_query"].strip()
    citations = int(row["citations"].strip())
    if source not in SOURCES or view not in ("page", "query") or start > end or citations < 0:
        raise ValueError("source, report_view, kỳ dữ liệu hoặc citations không hợp lệ")
    if view == "page" and (not page or query):
        raise ValueError("page view cần page và grounding_query trống")
    if view == "query" and (not query or page):
        raise ValueError("query view cần grounding_query và page trống")
    return source, start.isoformat(), end.isoformat(), view, page, query, citations


def ingest(csv_path, db_path=DB_PATH):
    if not db_path.is_file():
        print("[!] Chưa có data mart. Chạy ./setup.sh trước.")
        return 1
    with open(csv_path, newline="", encoding="utf-8-sig") as source_file:
        reader = csv.DictReader(source_file)
        if not FIELDS.issubset(reader.fieldnames or []):
            print(f"[!] CSV cần các cột: {', '.join(sorted(FIELDS))}")
            return 1
        try:
            rows = [parse_row(row) for row in reader]
        except (ValueError, KeyError) as exc:
            print(f"[!] CSV không hợp lệ: {exc}")
            return 1
    if not rows:
        print("[!] CSV không có bản ghi citation.")
        return 1
    conn = sqlite3.connect(db_path)
    try:
        if not ensure_not_sample(conn):
            return 1
        with conn:
            conn.executemany(
                "INSERT OR REPLACE INTO fact_ai_citations "
                "(source, period_start, period_end, report_view, page, grounding_query, citations) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
            conn.execute("INSERT OR REPLACE INTO meta VALUES ('dataset_mode', 'real')")
            for source in {row[0] for row in rows}:
                conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, 'real')",
                             (f"{source}_dataset_mode",))
                conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, datetime('now'))",
                             (f"{source}_last_ingest_at",))
    except sqlite3.Error as exc:
        print(f"[!] Không ghi được data mart: {exc}")
        return 1
    finally:
        conn.close()
    print(f"[+] Đã nạp {len(rows)} bản ghi citation từ {csv_path}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Nạp AI citation CSV đã chuẩn hóa")
    parser.add_argument("csv_file", help="CSV theo contract packs/web-analytics/ai_citations.md")
    args = parser.parse_args()
    sys.exit(ingest(Path(args.csv_file)))
