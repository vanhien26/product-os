#!/usr/bin/env python3
"""
Khởi tạo cơ sở dữ liệu SQLite phân tích cho Product OS.

Mặc định: chỉ tạo schema (chế độ 'empty').
--sample: nạp thêm dữ liệu GIẢ LẬP để demo (chế độ 'sample', luôn được gắn nhãn
          SAMPLE DATA trong meta.dataset_mode - cấm dùng kết luận kinh doanh).
--reset: xóa DB hiện tại và tạo lại từ đầu.
"""

import argparse
import re
import sqlite3
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
DB_PATH = WS_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


REAL_COLUMNS = {
    "fact_funnel_daily": ["step_3_conversions"],
    "fact_ads_daily": ["conversions"],
}


def _table_columns(conn: sqlite3.Connection, table: str) -> dict[str, str]:
    return {r[1]: (r[2] or "") for r in conn.execute(f"PRAGMA table_info({table})")}


def _extract_create(schema_sql: str, table: str) -> str | None:
    """Lấy block CREATE TABLE của `table` từ schema.sql."""
    m = re.search(
        rf"CREATE TABLE IF NOT EXISTS {table}\s*\((.*?)\n\);",
        schema_sql, re.DOTALL)
    if not m:
        return None
    return m.group(0)


def migrate_real_columns(conn: sqlite3.Connection, schema_sql: str) -> list[str]:
    """Rebuild bảng có cột conversions khai INTEGER -> REAL (SQLite không ALTER COLUMN).
    Chỉ chạy khi phát hiện affinity cũ; giữ nguyên toàn bộ dữ liệu."""
    migrated = []
    for table, cols in REAL_COLUMNS.items():
        if table not in {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}:
            continue
        types = _table_columns(conn, table)
        stale = [c for c in cols if c in types and "REAL" not in types[c].upper()]
        if not stale:
            continue
        create_sql = _extract_create(schema_sql, table)
        if not create_sql:
            print(f"[!] Không trích được CREATE TABLE cho {table}, bỏ qua migrate.")
            continue
        new_name = f"{table}__new"
        conn.execute(f"DROP TABLE IF EXISTS {new_name}")
        conn.execute(create_sql.replace(
            f"CREATE TABLE IF NOT EXISTS {table}",
            f"CREATE TABLE {new_name}"))
        old_cols = [c for c in types if c in _table_columns(conn, new_name)]
        col_list = ", ".join(old_cols)
        conn.execute(
            f"INSERT INTO {new_name} ({col_list}) SELECT {col_list} FROM {table}")
        conn.execute(f"DROP TABLE {table}")
        # legacy_alter_table: bỏ qua validate/rewrite view đang reference
        # bảng (views tự resolve lại sau khi rename về tên cũ)
        conn.execute("PRAGMA legacy_alter_table=ON")
        try:
            conn.execute(f"ALTER TABLE {new_name} RENAME TO {table}")
        finally:
            conn.execute("PRAGMA legacy_alter_table=OFF")
        migrated.append(table)
    return migrated


def init_schema(conn: sqlite3.Connection) -> None:
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema_sql)
    migrated = migrate_real_columns(conn, schema_sql)
    if migrated:
        print(f"[i] Đã migrate cột REAL: {', '.join(migrated)}")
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

    # ---- Demo SEO data: GSC daily + backlink/keyword/SERP snapshots ----
    # Khớp theme với 3 feature mẫu để mọi tab (Overview, Opportunities,
    # SEO Impact, Lifecycle) đều có gì hiển thị ở chế độ sample.
    seo_keywords = [
        # (keyword, base_clicks, base_imps, base_pos, page)
        ("công cụ tính toán chi phí", 95, 3200, 4.2, "/cong-cu/tinh-chi-phi"),
        ("tính chi phí online", 60, 2100, 6.8, "/cong-cu/tinh-chi-phi"),
        ("đăng ký tài khoản nhanh", 140, 4800, 2.1, "/dang-ky"),
        ("cách đăng ký tài khoản", 45, 1900, 8.5, "/huong-dan/dang-ky"),
        ("trợ lý ai thông minh", 22, 900, 11.3, "/tinh-nang/tro-ly-ai"),
        ("so sánh công cụ tính toán", 18, 640, 14.7, "/blog/so-sanh-cong-cu"),
        ("hướng dẫn sử dụng sản phẩm", 30, 1500, 9.4, "/huong-dan"),
        ("tính năng mới nhất", 12, 380, 18.2, "/tin-tuc"),
    ]
    gsc_rows = []
    for i in range(28, 0, -1):
        day_str = (today - timedelta(days=i)).isoformat()
        trend = 1.0 + (28 - i) * 0.015  # tăng nhẹ theo thời gian
        for kw, bc, bi, bp, page in seo_keywords:
            clicks = max(0, int(bc * trend * random.uniform(0.75, 1.25)))
            imps = max(1, int(bi * trend * random.uniform(0.8, 1.2)))
            pos = round(max(1.0, bp + random.uniform(-1.5, 1.5)), 1)
            gsc_rows.append((day_str, kw, clicks, imps, round(100.0 * clicks / imps, 2), pos, page))
    cursor.executemany(
        "INSERT OR REPLACE INTO fact_search_daily VALUES (?, ?, ?, ?, ?, ?, ?)", gsc_rows)

    # Backlink snapshots: 2 mốc (cách đây 7 ngày và hôm nay) để demo so sánh new/lost
    bl_targets = ["/cong-cu/tinh-chi-phi", "/dang-ky", "/huong-dan", "/tinh-nang/tro-ly-ai", "/"]
    bl_sources = [
        ("blog-review-abc.com", "dofollow"), ("technews.vn", "dofollow"),
        ("medium.com", "nofollow"), ("forum.example.org", "ugc"),
        ("directory-tools.io", "dofollow"), ("news-site.net", "dofollow"),
    ]
    old_date = (today - timedelta(days=7)).isoformat()
    new_date = today.isoformat()
    for snap_date, offset in ((old_date, 0), (new_date, 2)):
        for j, (src_dom, ltype) in enumerate(bl_sources):
            for k, tgt in enumerate(bl_targets):
                if (j + k + offset) % 3 != 0:
                    continue
                cursor.execute(
                    "INSERT OR REPLACE INTO fact_backlink_snapshot VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (snap_date, f"https://{src_dom}/post-{j}-{k}", f"https://example.com{tgt}",
                     src_dom, "example.com", f"anchor keyword {k}", ltype, "", "csv"))

    # Keyword demand snapshot (nguồn ngoài GSC)
    kwd_rows = [
        ("công cụ tính toán chi phí", 12100, 32, 1.2, 4),
        ("đăng ký tài khoản nhanh", 8900, 45, 2.8, 2),
        ("tính chi phí online", 6600, 28, 0.9, 7),
        ("trợ lý ai thông minh", 5400, 61, 3.5, 12),
        ("so sánh công cụ tính toán", 2900, 24, 1.1, 15),
        ("hướng dẫn sử dụng sản phẩm", 4400, 18, 0.6, 9),
    ]
    cursor.executemany(
        "INSERT OR REPLACE INTO fact_keyword_snapshot VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(new_date, kw, vol, kd, cpc, pos, "csv") for kw, vol, kd, cpc, pos in kwd_rows])

    # SERP snapshot: đối thủ đang chiếm các keyword mục tiêu
    serp_domains = ["competitor-a.com", "competitor-b.com", "big-guide.net", "example.com"]
    serp_rows = []
    for kw, *_ in kwd_rows:
        for pos, dom in enumerate(serp_domains, start=1):
            serp_rows.append((new_date, kw, pos, dom,
                              f"https://{dom}/{kw.replace(' ', '-')}", f"{kw} - hướng dẫn"))
    cursor.executemany(
        "INSERT OR REPLACE INTO fact_serp_snapshot VALUES (?, ?, ?, ?, ?, ?)", serp_rows)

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
