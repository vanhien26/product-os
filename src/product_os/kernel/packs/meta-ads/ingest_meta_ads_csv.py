#!/usr/bin/env python3
"""
Nạp dữ liệu Meta Ads (CSV export từ Ads Manager) vào bảng fact_ads_daily.

Hỗ trợ cả tên cột chuẩn hóa (date, campaign_id, spend...) lẫn tên cột mặc định
khi export từ Meta Ads Manager (Day, Campaign name, Amount spent (VND)...).

Usage:
    ./.venv/bin/python packs/meta-ads/ingest_meta_ads_csv.py /path/to/export.csv
"""

import argparse
import csv
import sqlite3
import sys
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"

sys.path.insert(0, str(REPO_ROOT / "packs" / "web-analytics"))
from _ingest_common import ensure_not_sample, mark_source_real  # noqa: E402


def _pick(row: dict, *candidates: str, default: str = "") -> str:
    lower_map = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
    for cand in candidates:
        c = cand.lower()
        if c in lower_map and lower_map[c] != "":
            return lower_map[c]
    for cand in candidates:
        c = cand.lower()
        for k, v in lower_map.items():
            if k.startswith(c) and v != "":
                return v
    return default


def _to_float(val: str) -> float:
    if not val:
        return 0.0
    try:
        return float(val.replace(",", "").strip())
    except ValueError:
        return 0.0


def _to_int(val: str) -> int:
    return int(round(_to_float(val)))


def parse_csv_rows(csv_path: Path, account_id: str = "", currency: str = "VND") -> list[dict]:
    """Đọc và chuẩn hóa các dòng từ CSV export Meta Ads Manager."""
    rows = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            date = _pick(raw, "date", "day", "reporting starts")
            if not date or date.lower() in ("total", "all"):
                continue
            cname = _pick(raw, "campaign_name", "campaign name")
            cid = _pick(raw, "campaign_id", "campaign id") or cname
            aname = _pick(raw, "adset_name", "ad set name")
            aid = _pick(raw, "adset_id", "ad set id") or aname
            acc = _pick(raw, "account_id", "account id", default=account_id)
            cur = _pick(raw, "currency", default=currency)
            rows.append({
                "date": date,
                "source": "meta_ads",
                "account_id": acc,
                "campaign_id": cid,
                "campaign_name": cname,
                "adset_id": aid,
                "adset_name": aname,
                "spend": _to_float(_pick(raw, "spend", "amount spent")),
                "currency": cur,
                "impressions": _to_int(_pick(raw, "impressions")),
                "clicks": _to_int(_pick(raw, "clicks", "link clicks", "clicks (all)")),
                "reach": _to_int(_pick(raw, "reach")),
                "conversions": _to_float(_pick(raw, "conversions", "purchases", "results")),
                "reported_revenue": _to_float(
                    _pick(raw, "reported_revenue", "purchases conversion value", "purchase conversion value")
                ),
            })
    return rows


def upsert_ads_rows(conn: sqlite3.Connection, rows: list[dict], adapter: str = "") -> int:
    """Ghi batch dòng vào fact_ads_daily và đánh dấu nguồn meta_ads là real."""
    if not rows:
        return 0
    conn.executemany(
        """INSERT OR REPLACE INTO fact_ads_daily
           (date, source, account_id, campaign_id, campaign_name, adset_id, adset_name,
            spend, currency, impressions, clicks, reach, conversions, reported_revenue)
           VALUES (:date, :source, :account_id, :campaign_id, :campaign_name, :adset_id, :adset_name,
                   :spend, :currency, :impressions, :clicks, :reach, :conversions, :reported_revenue)""",
        rows,
    )
    dates = [r["date"] for r in rows if r.get("date")]
    mark_source_real(conn, "meta_ads", adapter=adapter,
                     date_from=min(dates) if dates else "",
                     date_to=max(dates) if dates else "",
                     rows_upserted=len(rows))
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('dataset_mode', 'real')")
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('last_ingest_at', datetime('now'))")
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest Meta Ads CSV export into fact_ads_daily")
    parser.add_argument("csv_file", help="Đường dẫn file CSV export từ Meta Ads Manager")
    parser.add_argument("--account-id", default="", help="Meta Ad Account ID (vd: act_123456789)")
    parser.add_argument("--currency", default="VND", help="Đơn vị tiền tệ mặc định")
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

    rows = parse_csv_rows(csv_path, account_id=args.account_id, currency=args.currency)
    if not rows:
        print("[!] Không đọc được dòng dữ liệu hợp lệ nào từ CSV.")
        return 1

    conn = sqlite3.connect(db_path)
    try:
        if not ensure_not_sample(conn):
            return 1
        count = upsert_ads_rows(conn, rows, adapter="ingest_meta_ads_csv")
        conn.commit()
        print(f"[+] Đã nạp {count} dòng Meta Ads vào fact_ads_daily (dataset_mode='real').")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
