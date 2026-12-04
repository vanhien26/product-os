#!/usr/bin/env python3
"""
Nạp dữ liệu Google Ads (CSV export từ Google Ads UI) vào bảng fact_ads_daily.

Hỗ trợ tên cột mặc định khi export report từ Google Ads
(Day, Campaign, Campaign ID, Ad group, Ad group ID, Impr., Clicks, Cost,
Conversions, Conv. value...) lẫn tên cột chuẩn hóa.

Lưu ý: với source='google_ads', cột adset_id/adset_name trong fact_ads_daily
mang giá trị Ad Group ID/Name (đơn vị targeting gần nhất tương đương ad set Meta).

Usage:
    ./.venv/bin/python packs/google-ads/ingest_google_ads_csv.py /path/to/export.csv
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

SOURCE = "google_ads"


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
    import re
    s = val.replace("\xa0", "").strip()
    try:
        # "1.234.567,89" - nghìn bằng chấm, thập phân bằng phẩy (format VN)
        if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", s):
            return float(s.replace(".", "").replace(",", "."))
        # "1,234,567.89" - nghìn bằng phẩy, thập phân bằng chấm (format US)
        if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s):
            return float(s.replace(",", ""))
        # "1.234.567" - chỉ có chấm ngăn nghìn
        if re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
            return float(s.replace(".", ""))
        # Còn lại: dấu phân cách cuối cùng là thập phân nếu chỉ có 1-2 chữ số sau
        if "," in s and "." in s:
            if s.rfind(",") > s.rfind("."):
                return float(s.replace(".", "").replace(",", "."))
            return float(s.replace(",", ""))
        if "," in s:
            parts = s.split(",")
            return float(s.replace(",", ".") if len(parts[-1]) <= 2 else s.replace(",", ""))
        return float(s)
    except ValueError:
        return 0.0


def _to_int(val: str) -> int:
    return int(round(_to_float(val)))


def _norm_date(val: str) -> str:
    """Chuẩn hóa date về YYYY-MM-DD (hỗ trợ DD/MM/YYYY và MM/DD/YYYY phổ biến)."""
    val = (val or "").strip()
    if not val:
        return ""
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y"):
        try:
            from datetime import datetime
            return datetime.strptime(val, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return val


def parse_csv_rows(csv_path: Path, account_id: str = "", currency: str = "VND") -> list[dict]:
    """Đọc và chuẩn hóa các dòng từ CSV export Google Ads."""
    rows = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            date = _norm_date(_pick(raw, "date", "day", "segments.date", "reporting starts"))
            if not date or date.lower() in ("total", "all"):
                continue
            cname = _pick(raw, "campaign_name", "campaign name", "campaign")
            cid = _pick(raw, "campaign_id", "campaign id") or cname
            aname = _pick(raw, "adset_name", "ad group", "ad group name")
            aid = _pick(raw, "adset_id", "ad group id") or aname
            acc = _pick(raw, "account_id", "account id", "customer id", default=account_id)
            cur = _pick(raw, "currency", default=currency)
            rows.append({
                "date": date,
                "source": SOURCE,
                "account_id": acc,
                "campaign_id": cid,
                "campaign_name": cname,
                "adset_id": aid,
                "adset_name": aname,
                "spend": _to_float(_pick(raw, "spend", "cost", "amount spent")),
                "currency": cur,
                "impressions": _to_int(_pick(raw, "impressions", "impr.")),
                "clicks": _to_int(_pick(raw, "clicks")),
                "reach": 0,
                "conversions": _to_float(_pick(raw, "conversions", "conv.")),
                "reported_revenue": _to_float(
                    _pick(raw, "reported_revenue", "conv. value", "conversion value", "conversions value")
                ),
            })
    return rows


def upsert_ads_rows(conn: sqlite3.Connection, rows: list[dict], adapter: str = "") -> int:
    """Ghi batch dòng vào fact_ads_daily và đánh dấu nguồn google_ads là real."""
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
    mark_source_real(conn, SOURCE, adapter=adapter,
                     date_from=min(dates) if dates else "",
                     date_to=max(dates) if dates else "",
                     rows_upserted=len(rows))
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('dataset_mode', 'real')")
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('last_ingest_at', datetime('now'))")
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest Google Ads CSV export into fact_ads_daily")
    parser.add_argument("csv_file", help="Đường dẫn file CSV export từ Google Ads")
    parser.add_argument("--account-id", default="", help="Google Ads Customer ID (vd: 123-456-7890)")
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
        count = upsert_ads_rows(conn, rows, adapter="ingest_google_ads_csv")
        conn.commit()
        print(f"[+] Đã nạp {count} dòng Google Ads vào fact_ads_daily (dataset_mode='real').")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
