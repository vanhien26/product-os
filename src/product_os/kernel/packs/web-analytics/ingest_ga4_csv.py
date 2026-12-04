#!/usr/bin/env python3
"""
INGEST GA4 CSV -> fact_funnel_daily (pack web-analytics).

GA4 Explore không export thẳng format funnel 4 bước. Quy trình chuẩn:
  1. Trong GA4 Explore, tạo báo cáo theo Date x Event name (hoặc dùng
     scheduled export / Looker Studio -> Sheets -> CSV).
  2. Pivot/reshape thành CSV chuẩn hóa với header BẮT BUỘC:

       date,feature_id,feature_name,step_1_visits,step_2_engagements,
       step_3_conversions,step_4_value_events,revenue

     Trong đó mỗi cột step_N tương ứng 1 event/key event GA4 đã map
     theo packs/web-analytics/funnel.md. feature_id là khóa logic của
     funnel (ví dụ: 'feat_pricing', 'feat_onboarding').
  3. Chạy script này.

Ví dụ dòng:
  2026-11-01,feat_pricing,Bảng giá,15230,8410,1290,402,12500000

Sau khi nạp, script set meta.dataset_mode='real' và meta.last_ingest_at.
CSV là nguồn upsert theo (date, feature_id): dòng nào có trong CSV sẽ ghi đè
dòng đó, không xóa các ngày khác. Không ingest vào DB sample.
Revenue quy về đơn vị tiền của dự án - khai báo trong config.yaml nếu
không phải VND và đổi tên cột revenue_vnd trong schema instance.

Usage:
    ./.venv/bin/python packs/web-analytics/ingest_ga4_csv.py <file.csv>
"""

import argparse
import csv
import sqlite3
import sys
from datetime import date
from pathlib import Path

from _ingest_common import ensure_not_sample, mark_source_real

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"

REQUIRED = ["date", "feature_id", "step_1_visits", "step_2_engagements",
            "step_3_conversions", "step_4_value_events", "revenue"]


def ingest(csv_path: str) -> int:
    if not DB_PATH.exists():
        print("[!] Chưa có DB. Chạy ./setup.sh trước.")
        return 1

    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
        if missing:
            print(f"[!] CSV thiếu cột: {missing}")
            print(f"    Cần header: {', '.join(REQUIRED)}")
            return 1

        features = {}
        rows = []
        for r in reader:
            fid = r["feature_id"].strip()
            features.setdefault(fid, r.get("feature_name", fid).strip())
            rows.append((
                r["date"].strip(), fid,
                int(float(r["step_1_visits"] or 0)),
                int(float(r["step_2_engagements"] or 0)),
                float(r["step_3_conversions"] or 0),
                int(float(r["step_4_value_events"] or 0)),
                float(r["revenue"] or 0),
            ))

    if not rows:
        print("[!] Không có dòng dữ liệu hợp lệ.")
        return 1

    conn = sqlite3.connect(DB_PATH)
    if not ensure_not_sample(conn):
        conn.close()
        return 1

    today = date.today().isoformat()
    with conn:
        for fid, name in features.items():
            conn.execute(
                "INSERT OR IGNORE INTO dim_features "
                "(feature_id, feature_name, category, zone, status, created_at) "
                "VALUES (?, ?, 'web', 'transformation', 'active', ?)",
                (fid, name, today))
        conn.executemany(
            "INSERT OR REPLACE INTO fact_funnel_daily "
            "(date, feature_id, step_1_visits, step_2_engagements, "
            " step_3_conversions, step_4_value_events, revenue_vnd) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('dataset_mode', 'real')")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('last_ingest_at', datetime('now'))")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('ga4_source', 'csv_export')")
        mark_source_real(conn, "ga4", adapter="ingest_ga4_csv",
                         date_from=min(r[0] for r in rows),
                         date_to=max(r[0] for r in rows),
                         rows_upserted=len(rows))
    conn.close()

    print(f"[+] Đã ingest {len(rows)} bản ghi funnel từ {csv_path}")
    print(f"    -> fact_funnel_daily | {len(features)} features | dataset_mode='real'")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest GA4 funnel CSV vào fact_funnel_daily")
    parser.add_argument("csv_file", help="Đường dẫn CSV đã chuẩn hóa")
    args = parser.parse_args()
    sys.exit(ingest(args.csv_file))
