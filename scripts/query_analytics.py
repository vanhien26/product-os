#!/usr/bin/env python3
"""
CLI Query Tool for Product OS Data Mart (analytics.sqlite).
Hỗ trợ truy vấn tổng quan phễu, chi tiết tính năng và chạy câu lệnh SQL trực tiếp.

Tự động phát hiện dataset_mode trong bảng meta:
  - 'empty'  : chưa có dữ liệu -> in hướng dẫn nạp data
  - 'sample' : dữ liệu GIẢ LẬP -> in cảnh báo SAMPLE DATA trước mọi output
  - 'real'   : dữ liệu thật -> output bình thường
"""

import sys
import sqlite3
import argparse
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "07_ANALYTICS" / "data" / "analytics.sqlite"


def get_db_connection() -> sqlite3.Connection:
    if not DB_PATH.exists():
        print(f"[!] Database chưa tồn tại tại {DB_PATH}.")
        print("[!] Chạy trước: ./setup.sh  hoặc  ./.venv/bin/python 07_ANALYTICS/init_db.py")
        sys.exit(1)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def get_dataset_mode(conn: sqlite3.Connection) -> str:
    try:
        row = conn.execute("SELECT value FROM meta WHERE key='dataset_mode'").fetchone()
        return row["value"] if row else "unknown"
    except sqlite3.Error:
        return "unknown"


def print_mode_banner(mode: str) -> None:
    if mode == "sample":
        print("!" * 78)
        print("!!  CẢNH BÁO: ĐÂY LÀ DỮ LIỆU MẪU (SAMPLE DATA - RANDOM).")
        print("!!  CẤM dùng các con số dưới đây để kết luận kinh doanh.")
        print("!!  Nạp dữ liệu thật qua data adapter trong packs/ hoặc scripts/.")
        print("!" * 78)
    elif mode == "empty":
        print("[i] Data Mart đang ở chế độ EMPTY - chưa có dữ liệu.")
        print("[i] Nạp dữ liệu thật qua adapter, hoặc chạy demo: ./.venv/bin/python 07_ANALYTICS/init_db.py --reset --sample")
        print("-" * 78)


def has_funnel_data(conn: sqlite3.Connection) -> bool:
    try:
        row = conn.execute("SELECT COUNT(*) AS c FROM fact_funnel_daily").fetchone()
        return row["c"] > 0
    except sqlite3.Error:
        return False


def query_summary() -> None:
    conn = get_db_connection()
    mode = get_dataset_mode(conn)
    print_mode_banner(mode)

    if not has_funnel_data(conn):
        conn.close()
        return

    cursor = conn.cursor()
    cursor.execute("""
        SELECT feature_id, feature_name, zone, total_visits, total_engagements,
               total_conversions, total_revenue, end_to_end_cvr_pct
        FROM v_funnel_performance
        ORDER BY total_visits DESC
    """)
    rows = cursor.fetchall()
    conn.close()

    print("\n" + "=" * 85)
    print(" BẢNG TỔNG QUAN HIỆU SUẤT TÍNH NĂNG (PRODUCT OS ANALYTICS)")
    print("=" * 85)
    print(f"{'MÃ TÍNH NĂNG':<18} | {'TÊN TÍNH NĂNG':<25} | {'VÙNG':<12} | {'VISITS':>8} | {'CONV':>6} | {'CVR %':>7}")
    print("-" * 85)
    for r in rows:
        visits_str = f"{r['total_visits']:,}" if r["total_visits"] else "0"
        conv_str = f"{r['total_conversions']:,}" if r["total_conversions"] else "0"
        cvr_str = f"{r['end_to_end_cvr_pct']:.2f}%" if r["end_to_end_cvr_pct"] is not None else "N/A"
        print(f"{r['feature_id']:<18} | {r['feature_name'][:25]:<25} | {r['zone']:<12} | {visits_str:>8} | {conv_str:>6} | {cvr_str:>7}")
    print("=" * 85 + "\n")


def query_funnel(feature_id: str) -> None:
    conn = get_db_connection()
    mode = get_dataset_mode(conn)
    print_mode_banner(mode)

    cursor = conn.cursor()
    cursor.execute("""
        SELECT feature_name, total_visits, total_engagements, total_conversions,
               total_value_events, engagement_cvr_pct, conversion_cvr_pct, end_to_end_cvr_pct
        FROM v_funnel_performance
        WHERE feature_id = ?
    """, (feature_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        print(f"[!] Không tìm thấy tính năng có mã: {feature_id}")
        return

    print("\n" + "=" * 60)
    print(f" PHỄU CHUYỂN ĐỔI CHI TIẾT: {row['feature_name']} ({feature_id})")
    print("=" * 60)
    print(f" 1. Lượt tiếp cận (Visits)         : {row['total_visits']:,}")
    print(f"    └── Tỷ lệ tương tác            : {row['engagement_cvr_pct']:.2f}%")
    print(f" 2. Tương tác sâu (Engaged)        : {row['total_engagements']:,}")
    print(f"    └── Tỷ lệ chuyển đổi hành động : {row['conversion_cvr_pct']:.2f}%")
    print(f" 3. Hoàn tất chuyển đổi (Conv)     : {row['total_conversions']:,}")
    print(f" 4. Phát sinh giá trị / Giao dịch  : {row['total_value_events']:,}")
    print("-" * 60)
    print(f" [*] TỶ LỆ CHUYỂN ĐỔI TOÀN PHỄU    : {row['end_to_end_cvr_pct']:.2f}%")
    print("=" * 60 + "\n")


def query_check_dataset() -> None:
    conn = get_db_connection()
    mode = get_dataset_mode(conn)
    try:
        row = conn.execute(
            "SELECT value FROM meta WHERE key='last_ingest_at'").fetchone()
        last_ingest = row["value"] if row else "chưa từng ingest"
    except sqlite3.Error:
        last_ingest = "không đọc được"
    counts = {}
    for t in ("dim_features", "fact_funnel_daily", "dim_search_demand"):
        try:
            counts[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        except sqlite3.Error:
            counts[t] = "n/a"
    conn.close()
    print("\n[*] KIỂM TRA DATASET:")
    print(f"    dataset_mode   : {mode}")
    print(f"    last_ingest_at : {last_ingest}")
    for t, c in counts.items():
        print(f"    {t:<22}: {c}")
    if mode == "sample":
        print("[!] SAMPLE DATA - random, CẤM dùng kết luận kinh doanh.")
    elif mode == "empty":
        print("[i] Chưa có dữ liệu. Nạp qua adapter hoặc: ./.venv/bin/python 07_ANALYTICS/init_db.py --reset --sample")
    print()


def query_sql(sql_statement: str) -> None:
    conn = get_db_connection()
    mode = get_dataset_mode(conn)
    print_mode_banner(mode)
    cursor = conn.cursor()
    try:
        cursor.execute(sql_statement)
        rows = cursor.fetchall()
        cols = [d[0] for d in cursor.description]
        print("\n[*] Kết quả truy vấn SQL:")
        print(" | ".join(cols))
        print("-" * 60)
        for r in rows:
            print(" | ".join(str(v) for v in r))
        print(f"\n[+] Tổng số dòng: {len(rows)}\n")
    except Exception as e:
        print(f"[!] Lỗi truy vấn SQL: {e}")
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Truy vấn dữ liệu Product OS Data Mart")
    parser.add_argument("--summary", action="store_true", help="Xem bảng tổng quan hiệu suất các tính năng")
    parser.add_argument("--funnel", type=str, help="Xem phễu chi tiết của 1 mã tính năng cụ thể")
    parser.add_argument("--sql", type=str, help="Chạy câu lệnh SQL trực tiếp")
    parser.add_argument("--check-dataset", action="store_true",
                        help="Kiểm tra dataset_mode, độ mới và số bản ghi")

    args = parser.parse_args()

    if args.check_dataset:
        query_check_dataset()
    elif args.summary or (not args.funnel and not args.sql):
        query_summary()
    elif args.funnel:
        query_funnel(args.funnel)
    elif args.sql:
        query_sql(args.sql)


if __name__ == "__main__":
    main()
