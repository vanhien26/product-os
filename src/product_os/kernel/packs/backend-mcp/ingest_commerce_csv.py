#!/usr/bin/env python3
"""
Nạp doanh thu đơn hàng thực tế từ CSV export (WooCommerce, Haravan, Sapo, Shopify...)
vào bảng fact_commerce_daily để đối soát với GA4 và Meta Ads (v_ads_blended_roas).

Usage:
    ./.venv/bin/python packs/backend-mcp/ingest_commerce_csv.py /path/to/orders.csv --source woocommerce
"""

import argparse
import csv
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"

sys.path.insert(0, str(REPO_ROOT / "packs" / "web-analytics"))
from _ingest_common import ensure_not_sample  # noqa: E402


def _pick(row: dict, *candidates: str, default: str = "") -> str:
    lower_map = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
    for cand in candidates:
        c = cand.lower()
        if c in lower_map and lower_map[c] != "":
            return lower_map[c]
    return default


def _to_float(val: str) -> float:
    if not val:
        return 0.0
    try:
        return float(val.replace(",", "").strip())
    except ValueError:
        return 0.0


def _to_int(val: str, default: int = 1) -> int:
    if not val:
        return default
    try:
        return int(round(float(val.replace(",", "").strip())))
    except ValueError:
        return default


DEFAULT_EXCLUDED_STATUSES = {"cancelled", "canceled", "refunded", "voided", "failed"}


def aggregate_commerce_csv(csv_path: Path, source: str, currency: str = "VND",
                           default_feature: str = "core_funnel",
                           excluded_statuses: Optional[set] = None) -> list[dict]:
    """Đọc CSV đơn hàng (theo ngày hoặc từng order) và gom theo (date, feature_id, source).
    Tự động bỏ qua các đơn hàng có status nằm trong excluded_statuses."""
    skip_statuses = DEFAULT_EXCLUDED_STATUSES if excluded_statuses is None else excluded_statuses
    grouped: dict[tuple[str, str, str], dict] = {}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            status = _pick(raw, "status", "order_status", "financial_status").lower()
            if status and status in skip_statuses:
                continue
            date = _pick(raw, "date", "created_at", "order_date", "day")[:10]
            if not date:
                continue
            fid = _pick(raw, "feature_id", default=default_feature)
            cur = _pick(raw, "currency", default=currency)
            orders = _to_int(_pick(raw, "orders", "order_count"), default=1)
            revenue = _to_float(_pick(raw, "revenue", "total_price", "net_sales", "total"))
            key = (date, fid, source)
            if key not in grouped:
                grouped[key] = {
                    "date": date,
                    "feature_id": fid,
                    "orders": 0,
                    "revenue": 0.0,
                    "currency": cur,
                    "source": source,
                    "raw_count": 0,
                }
            grouped[key]["orders"] += orders
            grouped[key]["revenue"] += revenue
            grouped[key]["raw_count"] += 1
    return list(grouped.values())


def upsert_commerce_rows(conn: sqlite3.Connection, rows: list[dict]) -> int:
    """Ghi vào fact_commerce_daily (tự bảo đảm feature_id tồn tại trong dim_features)."""
    if not rows:
        return 0
    today = datetime.now().strftime("%Y-%m-%d")
    for fid in {r["feature_id"] for r in rows}:
        conn.execute(
            """INSERT OR IGNORE INTO dim_features
               (feature_id, feature_name, category, zone, status, created_at)
               VALUES (?, ?, 'core', 'foundation', 'active', ?)""",
            (fid, fid.replace("_", " ").title(), today),
        )
    conn.executemany(
        """INSERT OR REPLACE INTO fact_commerce_daily
           (date, feature_id, orders, revenue, currency, source, raw_count)
           VALUES (:date, :feature_id, :orders, :revenue, :currency, :source, :raw_count)""",
        rows,
    )
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('dataset_mode', 'real')")
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('last_ingest_at', datetime('now'))")
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest backend commerce CSV into fact_commerce_daily")
    parser.add_argument("csv_file", help="Đường dẫn file CSV đơn hàng/doanh thu")
    parser.add_argument("--source", default="csv_export", help="Nguồn backend (woocommerce, haravan, sapo...)")
    parser.add_argument("--currency", default="VND", help="Đơn vị tiền tệ mặc định")
    parser.add_argument(
        "--exclude-statuses",
        default=",".join(sorted(DEFAULT_EXCLUDED_STATUSES)),
        help="Danh sách trạng thái đơn bị loại bỏ, phân cách dấu phẩy",
    )
    parser.add_argument("--db", default=str(DB_PATH), help="Đường dẫn analytics.sqlite")
    args = parser.parse_args()

    csv_path = Path(args.csv_file).expanduser()
    if not csv_path.is_file():
        print(f"[!] Không thấy file CSV: {csv_path}")
        return 1

    db_path = Path(args.db)
    if not db_path.is_file():
        print(f"[!] Chưa có database tại {db_path}. Chạy ./setup.sh trước.")
        return 1

    excluded = {s.strip().lower() for s in args.exclude_statuses.split(",") if s.strip()}
    rows = aggregate_commerce_csv(
        csv_path, source=args.source, currency=args.currency, excluded_statuses=excluded
    )
    if not rows:
        print("[!] Không đọc được dòng dữ liệu hợp lệ nào từ CSV.")
        return 1

    conn = sqlite3.connect(db_path)
    try:
        if not ensure_not_sample(conn):
            return 1
        count = upsert_commerce_rows(conn, rows)
        conn.commit()
        print(f"[+] Đã nạp {count} dòng doanh thu thật vào fact_commerce_daily (source={args.source}).")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
