#!/usr/bin/env python3
"""
Nạp keyword demand từ nguồn ngoài (CSV export từ Ahrefs/Semrush/DataForSEO/
Google Keyword Planner) vào fact_keyword_snapshot (pack seo-intelligence).

Bổ sung cho dim_search_demand: bảng này là số liệu thị trường quan sát theo
snapshot_date (volume, độ khó, giá thầu, vị trí của mình nếu nguồn có).

Input CSV - cột bắt buộc:
    - keyword / query / key phrase

Cột tùy chọn (tự detect):
    - volume / monthly_search_volume / monthly searches
    - difficulty / keyword_difficulty / kd
    - cpc / cost per click / average cpc
    - position / our_position / rank / current position

LƯU Ý: keyword_difficulty KHÔNG so sánh chéo giữa các provider (thang điểm
mỗi nguồn một khác) - chỉ dùng tương đối trong cùng 1 nguồn.

Usage:
    ./.venv/bin/python packs/seo-intelligence/ingest_keywords_csv.py <file.csv>
    ./.venv/bin/python packs/seo-intelligence/ingest_keywords_csv.py <file.csv> --date 2026-12-01
"""

import argparse
import csv
import sqlite3
import sys
from datetime import date
from pathlib import Path

import sys as _s
_KERNEL = Path(__file__).resolve().parents[2]
_s.path.insert(0, str(_KERNEL))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
KERNEL_ROOT = _KERNEL
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"

sys.path.insert(0, str(KERNEL_ROOT / "packs" / "web-analytics"))
from _ingest_common import ensure_not_sample, mark_source_real  # noqa: E402

KW_CANDIDATES = ("keyword", "query", "key phrase", "search term", "keywords")
VOL_CANDIDATES = ("volume", "monthly_search_volume", "monthly searches", "avg monthly searches", "search volume")
KD_CANDIDATES = ("difficulty", "keyword_difficulty", "kd", "keyword difficulty")
CPC_CANDIDATES = ("cpc", "cost per click", "average cpc", "avg cpc")
POS_CANDIDATES = ("position", "our_position", "rank", "current position", "serp position")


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


def _to_float(val: str) -> float:
    text = (val or "").replace(",", "").replace("%", "").strip()
    try:
        return float(text)
    except ValueError:
        return 0.0


def ingest(csv_path: str, snapshot_date: str | None = None, source: str = "csv") -> int:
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
            if not kw:
                skipped += 1
                continue
            rows.append((
                snap,
                kw[:300],
                int(_to_float(_pick(raw, *VOL_CANDIDATES))),
                round(_to_float(_pick(raw, *KD_CANDIDATES)), 2),
                round(_to_float(_pick(raw, *CPC_CANDIDATES)), 4),
                round(_to_float(_pick(raw, *POS_CANDIDATES)), 1),
                source,
            ))

    if not rows:
        print(f"[!] Không có dòng hợp lệ (thiếu cột keyword). Bỏ qua {skipped} dòng.")
        return 1

    conn = sqlite3.connect(DB_PATH)
    if not ensure_not_sample(conn):
        conn.close()
        return 1

    with conn:
        conn.execute("DELETE FROM fact_keyword_snapshot WHERE snapshot_date = ? AND source = ?",
                     (snap, source))
        conn.executemany(
            "INSERT OR REPLACE INTO fact_keyword_snapshot "
            "(snapshot_date, keyword, monthly_volume, keyword_difficulty, cpc, "
            " our_position, source) VALUES (?,?,?,?,?,?,?)",
            rows)
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('keywords_dataset_mode', 'real')")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('keywords_last_ingest_at', datetime('now'))")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('keywords_source', ?)", (source,))
        mark_source_real(conn, "keywords", adapter="ingest_keywords_csv",
                         date_from=snap, date_to=snap, rows_upserted=len(rows))
    conn.close()

    print(f"[+] Đã ingest {len(rows)} keyword snapshot ({snap}) từ {csv_path}")
    if skipped:
        print(f"    Bỏ qua {skipped} dòng thiếu keyword.")
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Ingest keyword demand CSV vào fact_keyword_snapshot")
    p.add_argument("csv_file")
    p.add_argument("--date", default="", help="snapshot_date YYYY-MM-DD (mặc định hôm nay)")
    p.add_argument("--source", default="csv",
                   help="nhãn nguồn: csv | ahrefs | semrush | dataforseo | keyword_planner")
    args = p.parse_args()
    sys.exit(ingest(args.csv_file, snapshot_date=args.date or None, source=args.source))
