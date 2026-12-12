#!/usr/bin/env python3
"""Helper dùng chung cho các adapter ingest trong pack web-analytics."""

import sqlite3


def read_meta(conn: sqlite3.Connection, key: str):
    """Đọc 1 giá trị trong bảng meta, trả None nếu chưa có."""
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None
    except sqlite3.Error:
        return None


def ensure_not_sample(conn: sqlite3.Connection) -> bool:
    """Chặn ingest dữ liệu thật vào DB đang ở dataset_mode='sample'.

    Trả True nếu được phép ingest, False nếu DB là sample.
    """
    mode = read_meta(conn, "dataset_mode")
    if mode == "sample":
        print("[!] DB đang ở dataset_mode='sample' (dữ liệu giả lập).")
        print("    Không ingest dữ liệu thật vào DB mẫu để tránh trộn nguồn.")
        print("    Chạy: ./.venv/bin/python 07_ANALYTICS/init_db.py --reset")
        return False
    return True


def record_ingest_run(
    conn: sqlite3.Connection,
    source: str,
    adapter: str = "",
    date_from: str = "",
    date_to: str = "",
    rows_upserted: int = 0,
    status: str = "success",
    note: str = "",
) -> None:
    """Ghi 1 dòng lineage vào ingest_runs. Gọi trong cùng transaction với ingest."""
    # Self-healing cho DB tạo trước khi có bảng này
    conn.execute(
        "CREATE TABLE IF NOT EXISTS ingest_runs ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "run_at TEXT NOT NULL DEFAULT (datetime('now')), "
        "source TEXT NOT NULL, adapter TEXT DEFAULT '', "
        "date_from TEXT DEFAULT '', date_to TEXT DEFAULT '', "
        "rows_upserted INTEGER DEFAULT 0, status TEXT DEFAULT 'success', "
        "note TEXT DEFAULT '')"
    )
    conn.execute(
        "INSERT INTO ingest_runs (source, adapter, date_from, date_to, "
        "rows_upserted, status, note) VALUES (?,?,?,?,?,?,?)",
        (source, adapter, date_from, date_to, rows_upserted, status, note),
    )


def mark_source_real(
    conn: sqlite3.Connection,
    source: str,
    *,
    adapter: str = "",
    date_from: str = "",
    date_to: str = "",
    rows_upserted: int = 0,
) -> None:
    """Record a successful source ingest inside the caller's transaction.

    adapter/date_from/date_to/rows_upserted đi vào ingest_runs làm lineage.
    """
    if source not in ("ga4", "gsc", "meta_ads", "google_ads", "index",
                      "backlinks", "keywords", "serp"):
        raise ValueError(f"Unknown source: {source}")
    conn.execute(
        "INSERT OR REPLACE INTO meta (key, value) VALUES (?, 'real')",
        (f"{source}_dataset_mode",),
    )
    conn.execute(
        "INSERT OR REPLACE INTO meta (key, value) VALUES (?, datetime('now'))",
        (f"{source}_last_ingest_at",),
    )
    record_ingest_run(
        conn, source=source, adapter=adapter, date_from=date_from,
        date_to=date_to, rows_upserted=rows_upserted,
    )
