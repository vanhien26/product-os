#!/usr/bin/env python3
"""
INGEST GSC API -> fact_search_daily (pack web-analytics).

Yêu cầu:
  - Service account JSON được add vào GSC property (Settings > Users > Add user,
    quyền Full/Restricted) hoặc OAuth credentials.
  - Env vars:
      GSC_SITE_URL               : property URL dạng sc-domain:example.com hoặc https://example.com/
      GOOGLE_APPLICATION_CREDENTIALS : đường dẫn file service account JSON
        (hoặc GSC_CREDENTIALS_PATH - script ưu tiên biến này)

API: searchanalytics.query, dimensions [date, query] (+ page nếu --with-page).
Chunk theo tháng để tránh vượt rowLimit 25.000; phân trang bằng startRow.
CTR từ API là phân số 0-1 -> chuẩn hóa về phần trăm (0-100), ghi meta.gsc_ctr_unit.

Chống sai số:
  - Mỗi chunk tháng là replace idempotent: xóa đúng range trước khi ghi.
  - Không ingest vào DB sample; dataset_mode chỉ chuyển 'real' khi có dữ liệu.

Usage:
    ./.venv/bin/python packs/web-analytics/ingest_gsc_api.py --start 2026-10-01 --end 2026-11-15
    ./.venv/bin/python packs/web-analytics/ingest_gsc_api.py --days 30 --with-page
"""

import argparse
import os
import sqlite3
import sys
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path

from _ingest_common import ensure_not_sample, mark_source_real

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"

SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
ROW_LIMIT = 25000


def month_chunks(start: date, end: date):
    """Sinh (chunk_start, chunk_end) theo từng tháng dương lịch."""
    cur = start
    while cur <= end:
        last = min(end, date(cur.year, cur.month, monthrange(cur.year, cur.month)[1]))
        yield cur, last
        cur = last + timedelta(days=1)


def normalize_ctr(raw) -> float:
    """Chuẩn hóa CTR về phần trăm (0-100).

    GSC API trả phân số 0-1. Nếu nguồn đã trả phần trăm (>1) thì giữ nguyên
    để tránh nhân đôi sai đơn vị.
    """
    value = float(raw or 0)
    return round(value * 100, 4) if 0 <= value <= 1 else round(value, 4)


def build_service():
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except ImportError:
        print("[!] Thiếu thư viện Google. Chạy: ./.venv/bin/pip install google-api-python-client google-auth")
        sys.exit(1)

    site = os.environ.get("GSC_SITE_URL", "").strip()
    if not site:
        print("[!] Thiếu env GSC_SITE_URL (sc-domain:... hoặc https://...).")
        sys.exit(1)

    cred_path = os.environ.get("GSC_CREDENTIALS_PATH") or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if not cred_path or not Path(cred_path).is_file():
        print("[!] Thiếu credentials. Set GSC_CREDENTIALS_PATH hoặc GOOGLE_APPLICATION_CREDENTIALS")
        print("    trỏ tới file service account JSON đã được add vào GSC property.")
        sys.exit(1)

    creds = service_account.Credentials.from_service_account_file(cred_path, scopes=[SCOPE])
    return build("searchconsole", "v1", credentials=creds, cache_discovery=False), site


def query_range(service, site: str, start: date, end: date, with_page: bool):
    """Query 1 khoảng ngày, trả list rows thô từ API."""
    dims = ["date", "query"] + (["page"] if with_page else [])
    body = {
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "dimensions": dims,
        "rowLimit": ROW_LIMIT,
    }
    rows, start_row = [], 0
    while True:
        body["startRow"] = start_row
        resp = service.searchanalytics().query(siteUrl=site, body=body).execute()
        batch = resp.get("rows", [])
        rows.extend(batch)
        if len(batch) < ROW_LIMIT:
            break
        start_row += ROW_LIMIT
    return rows


def ingest(start: date, end: date, with_page: bool) -> int:
    if start > end:
        print(f"[!] --start ({start}) phải trước hoặc bằng --end ({end}).")
        return 1
    if not DB_PATH.exists():
        print("[!] Chưa có DB. Chạy ./setup.sh trước.")
        return 1

    conn = sqlite3.connect(DB_PATH)
    if not ensure_not_sample(conn):
        conn.close()
        return 1

    service, site = build_service()
    total = 0
    dimensions = "date,query,page" if with_page else "date,query"

    for c_start, c_end in month_chunks(start, end):
        raw = query_range(service, site, c_start, c_end, with_page)
        rows = []
        for r in raw:
            keys = r.get("keys", [])
            # dims: [date, query] hoặc [date, query, page]
            d, query = keys[0], keys[1]
            page = keys[2] if with_page and len(keys) > 2 else ""
            clicks = int(r.get("clicks", 0))
            impressions = int(r.get("impressions", 0))
            ctr = normalize_ctr(r.get("ctr", 0))
            position = float(r.get("position", 0))
            rows.append((d, query, clicks, impressions, ctr, position, page))

        with conn:
            conn.execute(
                "DELETE FROM fact_search_daily WHERE date BETWEEN ? AND ?",
                (c_start.isoformat(), c_end.isoformat()))
            if rows:
                conn.executemany(
                    "INSERT INTO fact_search_daily "
                    "(date, keyword, clicks, impressions, ctr, position, page) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
        total += len(rows)
        print(f"  [+] {c_start} -> {c_end}: {len(rows)} rows")

    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('gsc_source', 'api')")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('gsc_ctr_unit', 'percent')")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('gsc_dimensions', ?)",
            (dimensions,))
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('gsc_last_range', ?)",
            (f"{start.isoformat()}/{end.isoformat()}",))
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES "
            "('last_ingest_attempt_at', datetime('now'))")
        if total > 0:
            mark_source_real(conn, "gsc", adapter="ingest_gsc_api",
                             date_from=start.isoformat(), date_to=end.isoformat(),
                             rows_upserted=total)
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES "
                "('last_ingest_at', datetime('now'))")
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES "
                "('dataset_mode', 'real')")
    conn.close()

    if total > 0:
        print(f"[+] Hoàn tất: {total} bản ghi -> fact_search_daily | dataset_mode='real'")
    else:
        print("[!] Không có bản ghi nào. Giữ nguyên dataset_mode hiện tại.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest GSC API -> fact_search_daily")
    parser.add_argument("--start", help="Start date YYYY-MM-DD")
    parser.add_argument("--end", help="End date YYYY-MM-DD")
    parser.add_argument("--days", type=int, help="Số ngày gần nhất")
    parser.add_argument("--with-page", action="store_true",
                        help="Thêm dimension page (nhiều rows hơn, chi tiết hơn)")
    args = parser.parse_args()

    if args.days is not None:
        if args.days < 1:
            print("[!] --days phải >= 1.")
            return 1
        end = date.today() - timedelta(days=3)  # GSC data trễ ~2-3 ngày
        start = end - timedelta(days=args.days - 1)
    elif args.start and args.end:
        try:
            start = date.fromisoformat(args.start)
            end = date.fromisoformat(args.end)
        except ValueError:
            print("[!] Ngày phải đúng định dạng YYYY-MM-DD.")
            return 1
    else:
        print("[!] Cần --start/--end hoặc --days N")
        return 1

    return ingest(start, end, args.with_page)


if __name__ == "__main__":
    sys.exit(main())
