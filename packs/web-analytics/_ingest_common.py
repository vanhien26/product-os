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
