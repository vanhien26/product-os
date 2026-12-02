#!/usr/bin/env python3
"""
Khởi tạo cơ sở dữ liệu SQLite phân tích cho Product OS.

Mặc định: chỉ tạo schema (chế độ 'empty').
--sample: nạp thêm dữ liệu GIẢ LẬP để demo (chế độ 'sample', luôn được gắn nhãn
          SAMPLE DATA trong meta.dataset_mode - cấm dùng kết luận kinh doanh).
--reset: xóa DB hiện tại và tạo lại từ đầu.
"""

import argparse
import sqlite3
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
DB_PATH = WS_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO meta (key, value) VALUES ('dataset_mode', 'empty')")
        conn.execute(
            "INSERT OR IGNORE INTO meta (key, value) VALUES ('initialized_at', ?)",
            (datetime.now().isoformat(timespec="seconds"),))


def set_mode(conn: sqlite3.Connection, mode: str) -> None:
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('dataset_mode', ?)", (mode,))


def seed_sample(conn: sqlite3.Connection) -> None:
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM dim_features")
    if cursor.fetchone()[0] > 0:
        print("[!] dim_features đã có dữ liệu, bỏ qua nạp mẫu.")
        return

    features = [
        ("feat_calculator", "Bộ tính toán tiết kiệm chi phí", "utility", "transformation", "active", "2026-10-01"),
        ("feat_quick_onboarding", "Luồng đăng ký tài khoản 1 chạm", "onboarding", "foundation", "active", "2026-09-15"),
        ("feat_ai_assistant", "Trợ lý gợi ý thông minh", "ai_tool", "incubation", "testing", "2026-11-01"),
    ]
    cursor.executemany("INSERT INTO dim_features VALUES (?, ?, ?, ?, ?, ?)", features)

    today = datetime.now().date()
    daily_records = []
    for i in range(14, 0, -1):
        day_str = (today - timedelta(days=i)).isoformat()
        for fid, base_v, eng_lo, eng_hi, conv_lo, conv_hi in [
            ("feat_calculator", (1200, 1800), 0.35, 0.45, 0.12, 0.18),
            ("feat_quick_onboarding", (800, 1200), 0.50, 0.65, 0.40, 0.55),
            ("feat_ai_assistant", (300, 600), 0.20, 0.30, 0.08, 0.15),
        ]:
            visits = random.randint(*base_v)
            eng = int(visits * random.uniform(eng_lo, eng_hi))
            conv = int(eng * random.uniform(conv_lo, conv_hi))
            val = int(conv * random.uniform(0.4, 0.8))
            rev = val * random.randint(100000, 500000)
            daily_records.append((day_str, fid, visits, eng, conv, val, rev))

    cursor.executemany(
        "INSERT INTO fact_funnel_daily VALUES (?, ?, ?, ?, ?, ?, ?)", daily_records)

    keywords = [
        ("tính toán chi phí tiết kiệm", "feat_calculator", 12500, 3, 1, "transactional"),
        ("cách đăng ký tài khoản nhanh", "feat_quick_onboarding", 8900, 2, 1, "informational"),
        ("trợ lý ai thông minh", "feat_ai_assistant", 4500, 6, 2, "informational"),
    ]
    cursor.executemany("INSERT INTO dim_search_demand VALUES (?, ?, ?, ?, ?, ?)", keywords)
    conn.commit()


def main() -> int:
    parser = argparse.ArgumentParser(description="Khởi tạo Product OS Data Mart")
    parser.add_argument("--sample", action="store_true",
                        help="Nạp dữ liệu GIẢ LẬP để demo (dataset_mode=sample)")
    parser.add_argument("--reset", action="store_true", help="Xóa DB và tạo lại")
    args = parser.parse_args()

    if args.reset and DB_PATH.exists():
        DB_PATH.unlink()
        print(f"[*] Đã xóa DB cũ: {DB_PATH}")

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    print(f"[*] Khởi tạo Data Mart tại: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    init_schema(conn)

    if args.sample:
        print("[*] Nạp dữ liệu GIẢ LẬP (--sample)...")
        seed_sample(conn)
        set_mode(conn, "sample")
        print("[!] dataset_mode = 'sample': số liệu là random, CẤM dùng kết luận kinh doanh.")
    else:
        print("[+] Schema sẵn sàng, dataset_mode = 'empty'. Nạp data thật qua adapter trong packs/ hoặc --sample để demo.")

    conn.close()
    print("[+] Hoàn tất.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
