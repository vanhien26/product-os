#!/usr/bin/env python3
"""Validate analytics.sqlite đối chiếu DATA CONTRACT (07_ANALYTICS/data_contract.yaml).

Kiểm tra:
  1. Mọi bảng required tồn tại; bảng optional thiếu -> SKIP (không phải lỗi).
  2. Cột bắt buộc tồn tại với đúng kiểu affinity (TEXT/INTEGER/REAL).
  3. meta.dataset_mode tồn tại và thuộc enum {empty, sample, real}.
  4. Cột date không chứa giá trị sai format 'YYYY-MM-DD'.
  5. Freshness: MAX(date_column) quá freshness_days -> WARN (FAIL nếu --strict).

Exit code: 0 = pass (warn được phép), 1 = có vi phạm, 2 = không có DB.

Usage:
    ./.venv/bin/python scripts/check_data_contract.py [--strict] [--db PATH]
"""

import argparse
import re
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
import yaml

ROOT = WS_ROOT
CONTRACT_PATH = ROOT / "07_ANALYTICS" / "data_contract.yaml"
DEFAULT_DB = ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _norm_type(declared: str) -> str:
    d = (declared or "").upper()
    if "INT" in d:
        return "INTEGER"
    if "REAL" in d or "FLOA" in d or "DOUB" in d:
        return "REAL"
    return "TEXT"


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate data mart theo DATA CONTRACT")
    ap.add_argument("--strict", action="store_true",
                    help="Coi WARN stale là FAIL")
    ap.add_argument("--db", default=str(DEFAULT_DB))
    args = ap.parse_args()

    db = Path(args.db)
    if not db.is_file():
        print(f"[!] Không thấy DB: {db} - chạy product-os setup trước.")
        return 2
    if not CONTRACT_PATH.is_file():
        print(f"[!] Không thấy contract: {CONTRACT_PATH}")
        return 1

    contract = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8")) or {}
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    failures: list[str] = []
    warnings: list[str] = []
    try:
        existing = {
            r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")
        }

        # --- meta keys ---
        meta_cfg = contract.get("meta") or {}
        for key, spec in (meta_cfg.get("required_keys") or {}).items():
            row = conn.execute(
                "SELECT value FROM meta WHERE key=?", (key,)).fetchone()
            if row is None:
                failures.append(f"meta.{key}: thiếu key bắt buộc")
                continue
            allowed = (spec or {}).get("values")
            if allowed and row[0] not in allowed:
                failures.append(
                    f"meta.{key}='{row[0]}' không thuộc {allowed}")

        # --- tables ---
        today = date.today()
        for tname, tcfg in (contract.get("tables") or {}).items():
            if tname == "meta":
                continue
            required = bool((tcfg or {}).get("required"))
            if tname not in existing:
                if required:
                    failures.append(f"bảng '{tname}': thiếu (required)")
                continue

            info = {r[1]: r[2] for r in conn.execute(
                f"PRAGMA table_info({tname})")}
            for col, want_type in ((tcfg or {}).get("columns") or {}).items():
                if col not in info:
                    failures.append(f"{tname}.{col}: thiếu cột")
                    continue
                got = _norm_type(info[col])
                if got != want_type:
                    failures.append(
                        f"{tname}.{col}: kiểu '{info[col]}' "
                        f"(affinity {got}) != contract {want_type}")

            # date format check trên cột date_column
            dcol = (tcfg or {}).get("date_column")
            if dcol and dcol in info:
                bad = conn.execute(
                    f"SELECT COUNT(*) FROM {tname} "
                    f"WHERE {dcol} IS NOT NULL AND {dcol} != '' "
                    f"AND {dcol} NOT GLOB '????-??-??'").fetchone()[0]
                if bad:
                    failures.append(
                        f"{tname}.{dcol}: {bad} dòng sai format YYYY-MM-DD")

                # freshness
                days = (tcfg or {}).get("freshness_days")
                if days:
                    row = conn.execute(
                        f"SELECT MAX({dcol}) FROM {tname}").fetchone()
                    maxd = row[0] if row else None
                    if maxd:
                        try:
                            age = (today - datetime.strptime(
                                str(maxd)[:10], "%Y-%m-%d").date()).days
                            if age > days:
                                msg = (f"{tname}: dữ liệu mới nhất {maxd} "
                                       f"({age} ngày trước) > {days}d")
                                (warnings if not args.strict
                                 else failures).append(msg)
                        except ValueError:
                            pass
    finally:
        conn.close()

    mode_row = None
    try:
        conn2 = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        mode_row = conn2.execute(
            "SELECT value FROM meta WHERE key='dataset_mode'").fetchone()
        conn2.close()
    except sqlite3.Error:
        pass

    for w in warnings:
        print(f"[WARN] {w}")
    for f_ in failures:
        print(f"[FAIL] {f_}")

    if failures:
        print(f"\n[KẾT QUẢ] FAIL - {len(failures)} vi phạm contract "
              f"({len(warnings)} cảnh báo stale).")
        return 1
    mode = mode_row[0] if mode_row else "empty"
    print(f"[OK] Data mart đúng contract "
          f"(dataset_mode={mode}, {len(warnings)} cảnh báo stale).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
