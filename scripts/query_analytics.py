#!/usr/bin/env python3
"""
CLI Query Tool for Product OS Data Mart (analytics.sqlite).
Hỗ trợ truy vấn tổng quan phễu, chi tiết tính năng và chạy câu lệnh SQL trực tiếp.
"""

import sys
import sqlite3
import argparse
from pathlib import Path

def get_db_connection():
    repo_root = Path(__file__).resolve().parent.parent
    db_path = repo_root / "07_ANALYTICS" / "data" / "analytics.sqlite"
    if not db_path.exists():
        print(f"[!] Database chưa tồn tại tại {db_path}.")
        print("[!] Vui lòng chạy: python 07_ANALYTICS/init_db.py")
        sys.exit(1)
    return sqlite3.connect(db_path)

def query_summary():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT feature_id, feature_name, zone, total_visits, total_engagements, 
               total_conversions, total_revenue, end_to_end_cvr_pct
        FROM v_funnel_performance
        ORDER BY total_visits DESC
    """)
    rows = cursor.fetchall()
    conn.close()

    print("\n" + "="*85)
    print(" BẢNG TỔNG QUAN HIỆU SUẤT TÍNH NĂNG (PRODUCT OS ANALYTICS)")
    print("="*85)
    print(f"{'MÃ TÍNH NĂNG':<18} | {'TÊN TÍNH NĂNG':<25} | {'VÙNG':<12} | {'VISITS':>8} | {'CONV':>6} | {'CVR %':>7}")
    print("-" * 85)
    for r in rows:
        fid, name, zone, visits, eng, conv, rev, cvr = r
        visits_str = f"{visits:,}" if visits else "0"
        conv_str = f"{conv:,}" if conv else "0"
        cvr_str = f"{cvr:.2f}%" if cvr is not None else "N/A"
        print(f"{fid:<18} | {name[:25]:<25} | {zone:<12} | {visits_str:>8} | {conv_str:>6} | {cvr_str:>7}")
    print("="*85 + "\n")

def query_funnel(feature_id):
    conn = get_db_connection()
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

    name, visits, eng, conv, val, eng_cvr, conv_cvr, e2e_cvr = row
    print("\n" + "="*60)
    print(f" PHỄU CHUYỂN ĐỔI CHI TIẾT: {name} ({feature_id})")
    print("="*60)
    print(f" 1. Khách ghé thăm (Visits)      : {visits:,}")
    print(f"    └── Tỷ lệ tương tác          : {eng_cvr:.2f}%")
    print(f" 2. Trải nghiệm thử (Engaged)     : {eng:,}")
    print(f"    └── Tỷ lệ chuyển đổi hành động: {conv_cvr:.2f}%")
    print(f" 3. Hoàn tất chuyển đổi (Conv)   : {conv:,}")
    print(f" 4. Phát sinh giá trị / Đơn hàng : {val:,}")
    print("-" * 60)
    print(f" [*] TỶ LỆ CHUYỂN ĐỔI TOÀN PHỄU  : {e2e_cvr:.2f}%")
    print("="*60 + "\n")

def query_sql(sql_statement):
    conn = get_db_connection()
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

    args = parser.parse_args()

    if args.summary:
        query_summary()
    elif args.funnel:
        query_funnel(args.funnel)
    elif args.sql:
        query_sql(args.sql)
    else:
        query_summary()

if __name__ == "__main__":
    main()
