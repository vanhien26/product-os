#!/usr/bin/env python3
"""Kiểm soát độ mới nguồn tri thức theo knowledge_registry.yaml.

Phân biệt thời điểm sửa file vật lý (mtime) với kỳ dữ liệu nghiệp vụ (data_as_of).
Output: JSON + Markdown report vào 00_HARNESS_CORE/knowledge_freshness.{json,md}

Yêu cầu: pyyaml (cài qua setup.sh vào .venv).
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
ROOT = WS_ROOT
REGISTRY_PATH = ROOT / "00_HARNESS_CORE" / "knowledge_registry.yaml"
DEFAULT_JSON_OUT = ROOT / "00_HARNESS_CORE" / "knowledge_freshness.json"
DEFAULT_MD_OUT = ROOT / "00_HARNESS_CORE" / "knowledge_freshness.md"


def parse_date_str(val: str | None) -> date | None:
    if not val:
        return None
    val = val.strip()
    m_iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})", val)
    if m_iso:
        try:
            return date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
        except ValueError:
            return None
    m_month = re.match(r"^(\d{4})-(\d{2})$", val)
    if m_month:
        try:
            return date(int(m_month.group(1)), int(m_month.group(2)), 1)
        except ValueError:
            return None
    m_vn = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", val)
    if m_vn:
        try:
            return date(int(m_vn.group(3)), int(m_vn.group(2)), int(m_vn.group(1)))
        except ValueError:
            return None
    return None


def extract_sqlite_metadata(file_path: Path) -> tuple[date | None, str | None, str]:
    """Tìm max(date) trên bảng fact_/dim_; fallback sang meta.last_ingest_at."""
    try:
        uri = f"file:{file_path.resolve()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        cursor = conn.cursor()
        tables = [r[0] for r in cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        # Cột thời gian chấp nhận: date, *_date, *_at, day, timestamp.
        # Cột kế hoạch/hẹn (review_date, due_date, next_*) không phải kỳ dữ liệu.
        time_col_re = re.compile(r"^(date|day|timestamp|.+_date|.+_at)$")
        non_period_col_re = re.compile(r"(review|planned|plan_|due|next|expire|deadline)")
        # Chỉ đo kỳ dữ liệu trên bảng số liệu; bảng vận hành như
        # decision_audit_trail có review_date tương lai, không phải data_as_of.
        period_tables = [t for t in tables if t.startswith(("fact_", "dim_"))]
        best: tuple[date, str] | None = None
        for table in period_tables:
            cols = [c[1] for c in cursor.execute(f"PRAGMA table_info({table})").fetchall()]
            date_cols = [
                c for c in cols
                if time_col_re.match(c) and not non_period_col_re.search(c)
            ]
            for col in date_cols:
                try:
                    row = cursor.execute(
                        f"SELECT MAX({col}) FROM {table}").fetchone()
                except sqlite3.Error:
                    continue
                if row and row[0]:
                    d = parse_date_str(str(row[0]))
                    if d and (best is None or d > best[0]):
                        best = (d, f"sqlite:{table}.{col}")
        if best:
            conn.close()
            return best[0], f"Kỳ dữ liệu mới nhất {best[0].isoformat()}", best[1]

        meta: dict[str, str] = {}
        if "meta" in tables:
            try:
                meta = dict(cursor.execute("SELECT key, value FROM meta").fetchall())
            except sqlite3.Error:
                meta = {}
        conn.close()
        mode = str(meta.get("dataset_mode", "")).lower()
        if mode == "empty":
            return None, "Dataset empty, chưa có kỳ dữ liệu", "sqlite:meta:empty"
        for key in ("last_ingest_at", "initialized_at"):
            d = parse_date_str(str(meta.get(key) or ""))
            if d:
                label = "lần ingest gần nhất" if key == "last_ingest_at" else "lần khởi tạo"
                return d, f"Meta {label} {d.isoformat()}", f"sqlite:meta:{key}"
    except Exception:
        pass
    return None, None, "sqlite:unresolved"


def extract_json_metadata(file_path: Path) -> tuple[date | None, str | None, str]:
    try:
        raw = json.loads(file_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            for key in ("data_as_of", "as_of", "snapshot_date"):
                d = parse_date_str(raw.get(key) if isinstance(raw.get(key), str) else None)
                if d:
                    return d, d.isoformat(), f"json_key:{key}"
            dr = raw.get("date_range")
            if isinstance(dr, dict):
                d = parse_date_str(dr.get("end_date") or dr.get("end"))
                if d:
                    return d, f"{dr.get('start_date', dr.get('start', ''))} đến {d.isoformat()}", "json:date_range.end"
        elif isinstance(raw, list):
            dates = []
            for item in raw:
                if isinstance(item, dict) and "date" in item:
                    d = parse_date_str(item["date"])
                    if d:
                        dates.append(d)
            if dates:
                mx = max(dates)
                return mx, f"Bản ghi gần nhất ({mx.isoformat()})", "json_array:max_date"
    except Exception:
        pass
    return None, None, "json:unresolved"


def extract_markdown_metadata(file_path: Path) -> tuple[date | None, str | None, str]:
    try:
        content = file_path.read_text(encoding="utf-8")
        # Header markdown: cho phép bold/formatting quanh keyword
        # (vd "**Cập nhật:** 2026-11-28", "Last updated: 2025-09-01")
        m_update = re.search(
            r"(?:Cập nhật|Last updated|Updated|As of|Ngày cập nhật)"
            r"[^\d\n]{0,12}"
            r"([0-9]{1,2}/[0-9]{1,2}/[0-9]{4}|[0-9]{4}-[0-9]{2}(?:-[0-9]{2})?)",
            content)
        m_period = re.search(r"\*\*(?:Kỳ dữ liệu|Kỳ báo cáo|Period|Data period):\*\*\s*([^\|\n\r]+)", content)
        if m_update:
            d = parse_date_str(m_update.group(1))
            period = m_period.group(1).strip() if m_period else None
            return d, period, "markdown_header:updated"

        table_dates = re.findall(r"\|\s*\*\*(\d{4}-\d{2}-\d{2})\*\*\s*\|", content)
        if table_dates:
            valid = [p for p in (parse_date_str(d) for d in table_dates) if p]
            if valid:
                mx = max(valid)
                return mx, f"Bản ghi gần nhất ({mx.isoformat()})", "markdown_table:max_date"

        m_fm = re.search(r"^---\n.*?date:\s*([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}/[0-9]{1,2}/[0-9]{4})",
                         content, re.DOTALL)
        if m_fm:
            d = parse_date_str(m_fm.group(1))
            return d, "Frontmatter Date", "markdown_frontmatter:date"
    except Exception:
        pass
    return None, None, "markdown:unresolved"


def extract_source_metadata(file_path: Path, entry: dict) -> dict[str, Any]:
    st_mtime = file_path.stat().st_mtime
    file_dt = datetime.fromtimestamp(st_mtime, tz=timezone.utc)
    file_mtime_date = datetime.fromtimestamp(st_mtime).date()

    suffix = file_path.suffix.lower()
    data_as_of = data_period = None
    method = "none"
    if suffix in (".sqlite", ".db"):
        data_as_of, data_period, method = extract_sqlite_metadata(file_path)
    elif suffix == ".json":
        data_as_of, data_period, method = extract_json_metadata(file_path)
    elif suffix == ".md":
        data_as_of, data_period, method = extract_markdown_metadata(file_path)

    if entry.get("status") == "historical" and not data_period:
        data_period = "Dữ liệu đối chiếu lịch sử"

    return {
        "file_modified_at": file_dt.isoformat(),
        "file_mtime_date": file_mtime_date,
        "data_as_of": data_as_of,
        "data_period": data_period or (data_as_of.isoformat() if data_as_of else "Không xác định"),
        "extraction_method": method,
    }


def evaluate_freshness(entry: dict, metadata: dict[str, Any], reference_date: date) -> dict[str, Any]:
    freshness_days = entry.get("freshness_days")
    data_as_of = metadata.get("data_as_of")
    file_mtime_date = metadata["file_mtime_date"]
    file_age_days = (reference_date - file_mtime_date).days
    age_days = (reference_date - data_as_of).days if data_as_of else None

    status = "normative"
    warning = None
    if entry.get("status") == "historical":
        status = "historical"
    elif freshness_days is not None:
        if metadata.get("extraction_method") == "sqlite:meta:empty":
            status = "empty_dataset"
            warning = (f"Nguồn '{entry['id']}' đang ở dataset_mode=empty, chưa có kỳ dữ liệu để đánh giá. "
                       "Nạp dữ liệu thật trước khi dùng cho kết luận.")
        elif data_as_of is None:
            status = "unknown"
            warning = (f"Nguồn '{entry['id']}' có ngưỡng {freshness_days} ngày nhưng không trích xuất được "
                       "kỳ dữ liệu (data_as_of). Cần rà soát cấu trúc tệp.")
        elif age_days is not None and age_days < 0:
            status = "future_date_anomaly"
            warning = (f"Nguồn '{entry['id']}' có data_as_of ({data_as_of.isoformat()}) lớn hơn ngày đối chiếu "
                       f"({reference_date.isoformat()}). Dữ liệu có thể bị lỗi mốc thời gian.")
        elif age_days is not None and age_days <= freshness_days:
            status = "fresh"
        elif age_days is not None and age_days <= freshness_days + 3:
            status = "lag_reconciled"
            warning = (f"Nguồn '{entry['id']}' có độ trễ {age_days} ngày (ngưỡng {freshness_days} ngày). "
                       "Đang trong biên độ đối soát định kỳ.")
        else:
            status = "stale"
            warning = (f"CẢNH BÁO ĐỘ MỚI: Nguồn '{entry['id']}' kỳ '{metadata['data_period']}' "
                       f"(data_as_of: {data_as_of.isoformat() if data_as_of else 'None'}), đã cũ {age_days} ngày "
                       f"(vượt ngưỡng {freshness_days} ngày). Agent không dùng nguồn này kết luận kỳ hiện tại "
                       "mà chưa đối chiếu số liệu mới.")

    drift_notice = None
    if age_days is not None and file_age_days < age_days and abs(file_age_days - age_days) >= 3:
        drift_notice = (f"Tệp sửa gần đây ({file_age_days} ngày trước) nhưng kỳ dữ liệu là "
                        f"{data_as_of.isoformat() if data_as_of else 'None'} ({age_days} ngày trước). "
                        "Không nhầm thời điểm sửa tệp với độ mới số liệu.")

    return {
        "id": entry["id"],
        "path": entry.get("path", ""),
        "domain": entry.get("domain", "unknown"),
        "owner": entry.get("owner", "owner"),
        "authority": entry.get("authority", "reference"),
        "entry_status": entry.get("status", "active"),
        "freshness_threshold_days": freshness_days,
        "data_as_of": data_as_of.isoformat() if data_as_of else None,
        "data_period": metadata["data_period"],
        "file_modified_at": metadata["file_modified_at"],
        "file_mtime_date": file_mtime_date.isoformat(),
        "age_days": age_days,
        "file_age_days": file_age_days,
        "status": status,
        "extraction_method": metadata["extraction_method"],
        "warning": warning,
        "drift_notice": drift_notice,
    }


def scan_registry_freshness(registry_path: Path, reference_date: date | None = None) -> dict[str, Any]:
    try:
        import yaml
    except ImportError:
        print("[!] Thiếu pyyaml. Chạy: ./.venv/bin/pip install pyyaml", file=sys.stderr)
        sys.exit(1)

    reference_date = reference_date or date.today()
    registry = yaml.safe_load(registry_path.read_text(encoding="utf-8")) or {}
    entries = registry.get("entries", [])

    results, warnings = [], []
    for entry in entries:
        path_text = entry["path"]
        abs_path = (ROOT / path_text).resolve()
        if not abs_path.is_file():
            results.append({
                "id": entry["id"], "path": path_text, "domain": entry.get("domain", "unknown"),
                "owner": entry.get("owner", "owner"), "authority": entry.get("authority", "reference"),
                "entry_status": entry.get("status", "active"),
                "freshness_threshold_days": entry.get("freshness_days"),
                "data_as_of": None, "data_period": "Tệp không tồn tại",
                "file_modified_at": None, "file_mtime_date": None,
                "age_days": None, "file_age_days": None,
                "status": "missing_file", "extraction_method": "none",
                "warning": f"Không tìm thấy tệp: {path_text}", "drift_notice": None,
            })
            warnings.append(f"Tệp không tồn tại: {path_text}")
            continue
        meta = extract_source_metadata(abs_path, entry)
        res = evaluate_freshness(entry, meta, reference_date)
        results.append(res)
        if res.get("warning"):
            warnings.append(res["warning"])

    summary = {
        "total_sources_checked": len(results),
        "time_sensitive_sources": sum(1 for r in results if r["freshness_threshold_days"] is not None),
        "fresh_count": sum(1 for r in results if r["status"] == "fresh"),
        "stale_count": sum(1 for r in results if r["status"] == "stale"),
        "lag_reconciled_count": sum(1 for r in results if r["status"] == "lag_reconciled"),
        "normative_count": sum(1 for r in results if r["status"] == "normative"),
        "historical_count": sum(1 for r in results if r["status"] == "historical"),
        "empty_dataset_count": sum(1 for r in results if r["status"] == "empty_dataset"),
        "unknown_count": sum(1 for r in results if r["status"] in ("unknown", "missing_file", "future_date_anomaly")),
    }
    return {
        "version": "1.0",
        "reference_date": reference_date.isoformat(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": registry.get("mode", "observe"),
        "summary": summary,
        "sources": results,
        "warnings": warnings,
    }


def render_markdown(payload: dict[str, Any]) -> str:
    sum_data = payload["summary"]
    ref_date = payload["reference_date"]
    sources = payload["sources"]

    lines = [
        "# BÁO CÁO KIỂM SOÁT ĐỘ MỚI NGUỒN TRI THỨC (KNOWLEDGE FRESHNESS)",
        "",
        f"> **Thời điểm đối chiếu:** {ref_date} | **Chế độ:** {payload.get('mode', 'observe')} | "
        f"**Tổng số nguồn:** {sum_data['total_sources_checked']} | **Nguồn có hạn định:** {sum_data['time_sensitive_sources']}",
        "",
        "---",
        "",
        "## I. KẾT LUẬN TRỰC DIỆN (ACTION TITLE)",
        "",
        (f"> **Hệ thống phát hiện {sum_data['fresh_count']} nguồn đạt chuẩn độ mới, "
         f"{sum_data['lag_reconciled_count']} nguồn trong biên độ bù trễ, và {sum_data['stale_count']} nguồn đã cũ "
         "vượt ngưỡng khuyến nghị.**"),
        "",
        "## II. BẰNG CHỨNG & DỮ KIỆN ĐỘ MỚI (WHAT)",
        "",
        "| ID Nguồn | Đường dẫn | Kỳ dữ liệu | Data As Of | Tuổi DL | Ngưỡng | Trạng thái |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :---: |",
    ]

    for s in [s for s in sources if s["freshness_threshold_days"] is not None]:
        badge = {"fresh": "Fresh", "lag_reconciled": "Lag", "stale": "STALE",
                 "unknown": "Unknown", "empty_dataset": "Empty"}.get(s["status"], s["status"])
        age_str = f"{s['age_days']} ngày" if s["age_days"] is not None else "N/A"
        lines.append(
            f"| `{s['id']}` | {s['path']} | {s['data_period']} | {s['data_as_of'] or 'N/A'} | "
            f"{age_str} | {s['freshness_threshold_days']} ngày | {badge} |")

    lines += [
        "",
        "## III. NGUỒN QUY CHUẨN & LỊCH SỬ",
        "",
        "| ID Nguồn | Domain | Owner | Authority | Trạng thái | Kỳ dữ liệu |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for s in [s for s in sources if s["freshness_threshold_days"] is None]:
        lines.append(f"| `{s['id']}` | `{s['domain']}` | {s['owner']} | {s['authority']} | "
                     f"{s['entry_status']} | {s['data_period']} |")

    if payload.get("warnings"):
        lines += ["", "## IV. CẢNH BÁO", ""]
        for w in payload["warnings"]:
            lines.append(f"- {w}")

    lines += [
        "",
        "## V. HÀNH ĐỘNG (NOW WHAT)",
        "",
        "1. Nguồn `stale`: không dùng kết luận kỳ hiện tại; ingest dữ liệu mới hoặc hạ ngưỡng.",
        "2. Nguồn `missing_file`: sửa path trong knowledge_registry.yaml hoặc xóa entry.",
        "3. Nguồn `empty_dataset`: nạp dữ liệu thật rồi chạy lại, không kết luận từ dataset rỗng.",
        "4. Nguồn `normative`: tài liệu quy tắc, không có kỳ dữ liệu - không cần hành động.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Kiểm soát độ mới nguồn tri thức")
    parser.add_argument("--registry", default=str(REGISTRY_PATH))
    parser.add_argument("--as-of-date", help="Ngày đối chiếu YYYY-MM-DD (mặc định: hôm nay)")
    parser.add_argument("--json-out", default=str(DEFAULT_JSON_OUT))
    parser.add_argument("--md-out", default=str(DEFAULT_MD_OUT))
    parser.add_argument("--check", action="store_true", help="Exit 1 nếu có nguồn stale")
    args = parser.parse_args()

    ref_date = None
    if args.as_of_date:
        ref_date = parse_date_str(args.as_of_date)
        if not ref_date:
            print(f"Lỗi: định dạng ngày không hợp lệ: {args.as_of_date}", file=sys.stderr)
            return 1

    registry_file = Path(args.registry)
    if not registry_file.is_file():
        print(f"Lỗi: không tìm thấy registry tại {registry_file}", file=sys.stderr)
        return 1

    payload = scan_registry_freshness(registry_file, ref_date)

    json_path = Path(args.json_out)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    md_path = Path(args.md_out)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(render_markdown(payload), encoding="utf-8")

    s = payload["summary"]
    print(f"Freshness scan: {s['total_sources_checked']} sources, {s['fresh_count']} fresh, "
          f"{s['lag_reconciled_count']} lag, {s['stale_count']} stale, {s['normative_count']} normative.")
    print(f"JSON: {json_path}\nMarkdown: {md_path}")

    if args.check and s["stale_count"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
