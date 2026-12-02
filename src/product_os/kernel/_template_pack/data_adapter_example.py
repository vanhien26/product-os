#!/usr/bin/env python3
"""
DATA ADAPTER MẪU - ingest CSV vào fact_funnel_daily.

Đây là ví dụ tối thiểu để copy thành packs/<domain>/ingest_<source>.py.
CSV đầu vào yêu cầu header:
    date,feature_id,step_1_visits,step_2_engagements,step_3_conversions,step_4_value_events,revenue

Sau khi nạp dữ liệu THẬT, adapter phải set meta.dataset_mode = 'real'.
Dữ liệu mẫu KHÔNG được set 'real' - dùng init_db.py --sample cho demo.

Usage:
    ./.venv/bin/python packs/<domain>/ingest_<source>.py data.csv
"""

import argparse
import csv
import sqlite3
import sys
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"

REQUIRED_COLS = ["date", "feature_id", "step_1_visits", "step_2_engagements",
                 "step_3_conversions", "step_4_value_events", "revenue"]


def ingest(csv_path: str) -> int:
    if not DB_PATH.exists():
        print(f"[!] Chưa có DB. Chạy ./setup.sh trước.")
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # Đảm bảo feature tồn tại trong dim_features trước khi insert fact
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLS if c not in (reader.fieldnames or [])]
        if missing:
            print(f"[!] CSV thiếu cột: {missing}")
            sys.exit(1)

        rows, features = [], {}
        for row in reader:
            fid = row["feature_id"].strip()
            features.setdefault(fid, row.get("feature_name", fid))
            rows.append((
                row["date"].strip(), fid,
                int(row["step_1_visits"] or 0),
                int(row["step_2_engagements"] or 0),
                int(row["step_3_conversions"] or 0),
                int(row["step_4_value_events"] or 0),
                float(row["revenue"] or 0),
            ))

    from datetime import date
    today = date.today().isoformat()
    with conn:
        for fid, name in features.items():
            conn.execute(
                "INSERT OR IGNORE INTO dim_features (feature_id, feature_name, category, zone, status, created_at) "
                "VALUES (?, ?, 'imported', 'transformation', 'active', ?)",
                (fid, name, today))
        conn.executemany(
            "INSERT OR REPLACE INTO fact_funnel_daily "
            "(date, feature_id, step_1_visits, step_2_engagements, step_3_conversions, step_4_value_events, revenue_vnd) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('dataset_mode', 'real')")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('last_ingest_at', datetime('now'))")

    conn.close()
    print(f"[+] Đã ingest {len(rows)} bản ghi từ {csv_path} -> dataset_mode='real'")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_file", help="Đường dẫn file CSV")
    args = parser.parse_args()
    sys.exit(ingest(args.csv_file))
