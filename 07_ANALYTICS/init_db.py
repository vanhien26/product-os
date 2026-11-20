#!/usr/bin/env python3
"""
Khởi tạo cơ sở dữ liệu SQLite phân tích cho Product OS.
Tự động áp dụng schema.sql và nạp sẵn dữ liệu giả lập mẫu.
"""

import sqlite3
from pathlib import Path
from datetime import datetime, timedelta
import random

def init_database():
    current_dir = Path(__file__).resolve().parent
    db_path = current_dir / "data" / "analytics.sqlite"
    schema_path = current_dir / "schema.sql"

    # Tạo thư mục data nếu chưa có
    db_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"[*] Khởi tạo cơ sở dữ liệu tại: {db_path}")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Đọc và chạy schema
    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()
    cursor.executescript(schema_sql)

    # Kiểm tra xem đã có dữ liệu chưa
    cursor.execute("SELECT COUNT(*) FROM dim_features")
    count = cursor.fetchone()[0]
    
    if count == 0:
        print("[*] Nạp dữ liệu mẫu giả định (Dummy Data)...")
        # 1. Thêm 3 tính năng mẫu
        features = [
            ("feat_calculator", "Bộ tính toán tiết kiệm chi phí", "utility", "transformation", "active", "2026-10-01"),
            ("feat_quick_onboarding", "Luồng đăng ký tài khoản 1 chạm", "onboarding", "foundation", "active", "2026-09-15"),
            ("feat_ai_assistant", "Trợ lý gợi ý thông minh", "ai_tool", "incubation", "testing", "2026-11-01"),
        ]
        cursor.executemany(
            "INSERT INTO dim_features VALUES (?, ?, ?, ?, ?, ?)", features
        )

        # 2. Thêm số liệu 14 ngày gần nhất
        today = datetime.now().date()
        daily_records = []
        for i in range(14, 0, -1):
            day_str = (today - timedelta(days=i)).isoformat()
            
            # Tính năng Calculator
            visits_1 = random.randint(1200, 1800)
            eng_1 = int(visits_1 * random.uniform(0.35, 0.45))
            conv_1 = int(eng_1 * random.uniform(0.12, 0.18))
            val_1 = int(conv_1 * random.uniform(0.60, 0.80))
            rev_1 = val_1 * random.randint(150000, 300000)
            daily_records.append((day_str, "feat_calculator", visits_1, eng_1, conv_1, val_1, rev_1))

            # Tính năng Onboarding
            visits_2 = random.randint(800, 1200)
            eng_2 = int(visits_2 * random.uniform(0.50, 0.65))
            conv_2 = int(eng_2 * random.uniform(0.40, 0.55))
            val_2 = int(conv_2 * random.uniform(0.30, 0.50))
            rev_2 = val_2 * random.randint(100000, 200000)
            daily_records.append((day_str, "feat_quick_onboarding", visits_2, eng_2, conv_2, val_2, rev_2))

            # Tính năng AI Assistant
            visits_3 = random.randint(300, 600)
            eng_3 = int(visits_3 * random.uniform(0.20, 0.30))
            conv_3 = int(eng_3 * random.uniform(0.08, 0.15))
            val_3 = int(conv_3 * random.uniform(0.40, 0.60))
            rev_3 = val_3 * random.randint(200000, 500000)
            daily_records.append((day_str, "feat_ai_assistant", visits_3, eng_3, conv_3, val_3, rev_3))

        cursor.executemany(
            "INSERT INTO fact_funnel_daily VALUES (?, ?, ?, ?, ?, ?, ?)", daily_records
        )

        # 3. Thêm từ khóa tìm kiếm mẫu
        keywords = [
            ("tính toán chi phí tiết kiệm", "feat_calculator", 12500, 3, 1, "transactional"),
            ("cách đăng ký tài khoản nhanh", "feat_quick_onboarding", 8900, 2, 1, "informational"),
            ("trợ lý ai thông minh", "feat_ai_assistant", 4500, 6, 2, "informational"),
        ]
        cursor.executemany(
            "INSERT INTO dim_search_demand VALUES (?, ?, ?, ?, ?, ?)", keywords
        )

        conn.commit()
        print("[+] Đã nạp thành công 3 tính năng, 42 bản ghi số liệu ngày và 3 từ khóa mẫu.")
    else:
        print("[!] Database đã có dữ liệu, bỏ qua bước nạp mẫu.")

    conn.close()
    print("[+] Hoàn tất khởi tạo Data Mart SQLite!")

if __name__ == "__main__":
    init_database()
