#!/usr/bin/env python3
"""
Nạp backlink profile (CSV export từ Ahrefs/Semrush/Moz/DataForSEO) vào
fact_backlink_snapshot (pack seo-intelligence).

Input: CSV với các cột (tên linh hoạt, tự detect không phân biệt hoa thường,
có thể kèm hậu tố nguồn như "Linking page", "Target URL", "Anchor"):

  Bắt buộc:
    - source_url / linking page / referring page : URL trang chứa link trỏ đi
    - target_url / linked url / target            : URL được trỏ tới

  Tùy chọn:
    - anchor / anchor_text / link anchor          : anchor text
    - link_type / type / link type                : dofollow | nofollow | ugc | sponsored
    - rel / rel_attr                              : thuộc tính rel thô
    - source_domain / target_domain               : tự suy ra từ URL nếu thiếu
    - first_seen / last_seen                      : ngày đầu/cuối thấy (tham khảo)

Mỗi lần ingest tạo 1 snapshot_date (= hôm nay, hoặc --date YYYY-MM-DD).
So sánh 2 snapshot gần nhất để suy ra link mới/mất - xem v_backlink_profile
và seo_impact.py trong product_os.

Sau ingest: meta.backlinks_dataset_mode='real' + ingest_runs lineage.

Usage:
    ./.venv/bin/python packs/seo-intelligence/ingest_backlinks_csv.py <file.csv>
    ./.venv/bin/python packs/seo-intelligence/ingest_backlinks_csv.py <file.csv> --date 2026-12-01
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
from _ingest_common import ensure_not_sample, mark_source_real, record_ingest_run  # noqa: E402

SRC_CANDIDATES = ("source_url", "linking page", "referring page", "source page", "from url", "source")
TGT_CANDIDATES = ("target_url", "linked url", "target", "to url", "destination", "target page")
ANCHOR_CANDIDATES = ("anchor", "anchor_text", "anchor text", "link anchor", "link text")
TYPE_CANDIDATES = ("link_type", "link type", "type", "dofollow", "link classification")
REL_CANDIDATES = ("rel", "rel_attr", "rel attribute", "rel attributes")
SDOM_CANDIDATES = ("source_domain", "linking domain", "referring domain", "source domain")
TDOM_CANDIDATES = ("target_domain", "target domain", "linked domain")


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


def _domain(url: str) -> str:
    try:
        host = urlparse(url if "://" in url else "https://" + url).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""


def _norm_link_type(raw: str) -> str:
    t = (raw or "").strip().lower()
    if "sponsored" in t:
        return "sponsored"
    if "ugc" in t:
        return "ugc"
    if "nofollow" in t:
        return "nofollow"
    if "dofollow" in t or "follow" in t:
        return "dofollow"
    return t[:32]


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
            src = _pick(raw, *SRC_CANDIDATES)
            tgt = _pick(raw, *TGT_CANDIDATES)
            if not src or not tgt:
                skipped += 1
                continue
            sdom = _pick(raw, *SDOM_CANDIDATES) or _domain(src)
            tdom = _pick(raw, *TDOM_CANDIDATES) or _domain(tgt)
            rows.append((
                snap, src, tgt, sdom, tdom,
                _pick(raw, *ANCHOR_CANDIDATES)[:500],
                _norm_link_type(_pick(raw, *TYPE_CANDIDATES, *REL_CANDIDATES)),
                _pick(raw, *REL_CANDIDATES)[:200],
                source,
            ))

    if not rows:
        print(f"[!] Không có dòng hợp lệ (thiếu source_url/target_url). Bỏ qua {skipped} dòng.")
        return 1

    conn = sqlite3.connect(DB_PATH)
    if not ensure_not_sample(conn):
        conn.close()
        return 1

    # Xóa snapshot cùng ngày trước khi ghi lại (idempotent re-ingest)
    with conn:
        conn.execute("DELETE FROM fact_backlink_snapshot WHERE snapshot_date = ?", (snap,))
        conn.executemany(
            "INSERT OR REPLACE INTO fact_backlink_snapshot "
            "(snapshot_date, source_url, target_url, source_domain, target_domain, "
            " anchor_text, link_type, rel_attr, source) VALUES (?,?,?,?,?,?,?,?,?)",
            rows)
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('backlinks_dataset_mode', 'real')")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('backlinks_last_ingest_at', datetime('now'))")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('backlinks_source', ?)", (source,))
        mark_source_real(conn, "backlinks", adapter="ingest_backlinks_csv",
                         date_from=snap, date_to=snap, rows_upserted=len(rows))
    conn.close()

    print(f"[+] Đã ingest {len(rows)} backlink (snapshot {snap}) từ {csv_path}")
    if skipped:
        print(f"    Bỏ qua {skipped} dòng thiếu source_url/target_url.")
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Ingest backlink CSV vào fact_backlink_snapshot")
    p.add_argument("csv_file")
    p.add_argument("--date", default="", help="snapshot_date YYYY-MM-DD (mặc định hôm nay)")
    p.add_argument("--source", default="csv",
                   help="nhãn nguồn: csv | ahrefs | semrush | dataforseo")
    args = p.parse_args()
    sys.exit(ingest(args.csv_file, snapshot_date=args.date or None, source=args.source))
