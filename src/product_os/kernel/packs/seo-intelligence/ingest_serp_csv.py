#!/usr/bin/env python3
"""
Nạp SERP snapshot - ai đang rank cho keyword mục tiêu (competitor
intelligence) vào fact_serp_snapshot (pack seo-intelligence).

Input CSV - cột:
    Bắt buộc:
        - keyword / query
        - position / pos / rank
        - domain / site / competitor
    Tùy chọn:
        - url / page / link
        - title / page title

Mỗi dòng = 1 kết quả organic tại 1 vị trí cho 1 keyword trong snapshot_date
(mặc định hôm nay, --date để chỉ định). Chỉ nên ingest top 10-20 vị trí/keyword
để giữ bảng gọn.

Usage:
    ./.venv/bin/python packs/seo-intelligence/ingest_serp_csv.py <file.csv>
    ./.venv/bin/python packs/seo-intelligence/ingest_serp_csv.py <file.csv> --date 2026-12-01
"""

import argparse
import csv
import sqlite3
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import sys as _s
_KERNEL = Path(__file__).resolve().parents[2]
_s.path.insert(0, str(_KERNEL))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
KERNEL_ROOT = _KERNEL
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"

sys.path.insert(0, str(KERNEL_ROOT / "packs" / "web-analytics"))
from _ingest_common import ensure_not_sample, mark_source_real  # noqa: E402

KW_CANDIDATES = ("keyword", "query", "key phrase", "search term")
POS_CANDIDATES = ("position", "pos", "rank", "serp position")
DOM_CANDIDATES = ("domain", "site", "competitor", "competitor domain")
URL_CANDIDATES = ("url", "page", "link", "result url")
TITLE_CANDIDATES = ("title", "page title", "result title")


def _pick(row: dict, *candidates: str, default: str = "") -> str:
    lower_map = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
    for cand in candidates:
        if cand in lower_map and lower_map[cand] != "":
            return lower_map[cand]
    for cand in candidates:
        for k, v in lower_map.items():
            if k.startswith(cand) and v != "":
                return v
    return default


def _to_int(val: str) -> int:
    try:
        return int(float((val or "0").replace(",", "")))
    except ValueError:
        return 0


def _domain(url: str) -> str:
    try:
        host = urlparse(url if "://" in url else "https://" + url).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""


def ingest(csv_path: str, snapshot_date: str | None = None) -> int:
    if not DB_PATH.exists():
        print("[!] Chưa có DB. Chạy ./setup.sh hoặc 07_ANALYTICS/init_db.py trước.")
        return 1

    snap = snapshot_date or date.today().isoformat()
    rows = []
    skipped = 0
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            print("[!] CSV rỗng hoặc thiếu header.")
            return 1
        for raw in reader:
            kw = _pick(raw, *KW_CANDIDATES)
            pos = _to_int(_pick(raw, *POS_CANDIDATES))
            dom = _pick(raw, *DOM_CANDIDATES) or _domain(_pick(raw, *URL_CANDIDATES))
            if not kw or not dom or pos <= 0:
                skipped += 1
                continue
            rows.append((
                snap, kw[:300], pos, dom[:255],
                _pick(raw, *URL_CANDIDATES)[:1000],
                _pick(raw, *TITLE_CANDIDATES)[:500],
            ))

    if not rows:
        print(f"[!] Không có dòng hợp lệ (cần keyword + position + domain/url). Bỏ qua {skipped} dòng.")
        return 1

    conn = sqlite3.connect(DB_PATH)
    if not ensure_not_sample(conn):
        conn.close()
        return 1

    with conn:
        conn.execute("DELETE FROM fact_serp_snapshot WHERE snapshot_date = ?", (snap,))
        conn.executemany(
            "INSERT OR REPLACE INTO fact_serp_snapshot "
            "(snapshot_date, keyword, position, domain, url, title) VALUES (?,?,?,?,?,?)",
            rows)
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('serp_dataset_mode', 'real')")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('serp_last_ingest_at', datetime('now'))")
        mark_source_real(conn, "serp", adapter="ingest_serp_csv",
                         date_from=snap, date_to=snap, rows_upserted=len(rows))
    conn.close()

    print(f"[+] Đã ingest {len(rows)} SERP rows ({snap}) từ {csv_path}")
    if skipped:
        print(f"    Bỏ qua {skipped} dòng thiếu keyword/position/domain.")
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Ingest SERP snapshot CSV vào fact_serp_snapshot")
    p.add_argument("csv_file")
    p.add_argument("--date", default="", help="snapshot_date YYYY-MM-DD (mặc định hôm nay)")
    args = p.parse_args()
    sys.exit(ingest(args.csv_file, snapshot_date=args.date or None))
