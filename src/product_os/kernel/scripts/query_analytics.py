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
from datetime import datetime
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
DB_PATH = WS_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"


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


def fmt_int(value) -> str:
    """Format số nguyên, None thành 0 để không crash khi feature chưa có fact."""
    return f"{value:,}" if value is not None else "0"


def fmt_num(value) -> str:
    """Format số (kể cả lẻ) - dùng cho conversions có thể fractional."""
    if value is None:
        return "0"
    f = float(value)
    return f"{f:,.1f}".rstrip("0").rstrip(".") if f != int(f) else f"{int(f):,}"


def fmt_pct(value) -> str:
    """Format phần trăm, None thành N/A thay vì crash."""
    return f"{value:.2f}%" if value is not None else "N/A"


def parse_ts(value):
    """Parse timestamp từ meta (SQLite datetime hoặc ISO), trả None nếu lỗi."""
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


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
        visits_str = fmt_int(r["total_visits"])
        conv_str = fmt_num(r["total_conversions"])
        cvr_str = fmt_pct(r["end_to_end_cvr_pct"])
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
    print(f" 1. Lượt tiếp cận (Visits)         : {fmt_int(row['total_visits'])}")
    print(f"    └── Tỷ lệ tương tác            : {fmt_pct(row['engagement_cvr_pct'])}")
    print(f" 2. Tương tác sâu (Engaged)        : {fmt_int(row['total_engagements'])}")
    print(f"    └── Tỷ lệ chuyển đổi hành động : {fmt_pct(row['conversion_cvr_pct'])}")
    print(f" 3. Hoàn tất chuyển đổi (Conv)     : {fmt_num(row['total_conversions'])}")
    print(f" 4. Phát sinh giá trị / Giao dịch  : {fmt_int(row['total_value_events'])}")
    print("-" * 60)
    print(f" [*] TỶ LỆ CHUYỂN ĐỔI TOÀN PHỄU    : {fmt_pct(row['end_to_end_cvr_pct'])}")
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
    try:
        row = conn.execute(
            "SELECT value FROM meta WHERE key='last_ingest_attempt_at'").fetchone()
        last_attempt = row["value"] if row else "chưa có"
    except sqlite3.Error:
        last_attempt = "không đọc được"
    try:
        row = conn.execute(
            "SELECT value FROM meta WHERE key='gsc_ctr_unit'").fetchone()
        ctr_unit = row["value"] if row else "chưa khai báo"
    except sqlite3.Error:
        ctr_unit = "không đọc được"

    counts = {}
    for t in ("dim_features", "fact_funnel_daily", "fact_search_daily",
              "fact_ai_citations", "fact_commerce_daily", "fact_ads_daily",
              "dim_search_demand", "fact_index_daily", "decision_audit_trail"):
        try:
            counts[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        except sqlite3.Error:
            counts[t] = "n/a"
    conn.close()

    print("\n[*] KIỂM TRA DATASET:")
    print(f"    dataset_mode   : {mode}")
    print(f"    last_ingest_at : {last_ingest}")
    print(f"    last_attempt   : {last_attempt}")
    print(f"    gsc_ctr_unit   : {ctr_unit}")
    for t, c in counts.items():
        print(f"    {t:<22}: {c}")

    ingested_at = parse_ts(last_ingest)
    if ingested_at is not None:
        age_days = (datetime.now() - ingested_at).days
        print(f"    độ mới         : {age_days} ngày")
        if age_days > 7:
            print("[!] Dữ liệu có thể stale (>7 ngày). Chạy lại ingest trước khi kết luận.")

    if mode == "sample":
        print("[!] SAMPLE DATA - random, CẤM dùng kết luận kinh doanh.")
    elif mode == "empty":
        print("[i] Chưa có dữ liệu. Nạp qua adapter hoặc: ./.venv/bin/python 07_ANALYTICS/init_db.py --reset --sample")
    elif mode == "real" and all(counts.get(t) == 0 for t in (
        "fact_funnel_daily", "fact_search_daily", "fact_ai_citations",
        "fact_commerce_daily")):
        print("[!] dataset_mode='real' nhưng chưa có fact row nào. Kiểm tra lại adapter.")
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
