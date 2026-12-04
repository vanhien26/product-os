#!/usr/bin/env python3
"""
INGEST GA4 DATA API -> fact_funnel_daily (pack web-analytics).

Yêu cầu:
  - Service account JSON có quyền "Viewer" trên GA4 property.
  - Env vars:
      GA4_PROPERTY_ID            : Property ID (số, không gồm 'G-')
      GOOGLE_APPLICATION_CREDENTIALS : đường dẫn file service account JSON
        (hoặc GA4_CREDENTIALS_PATH - script ưu tiên biến này)
  - Event map YAML khai báo feature -> event/metric của từng bước funnel.
    Mặc định đọc packs/web-analytics/ga4_event_map.yaml;
    override bằng --map <file>.

Cơ chế query (GA4 Data API v1beta):
  - kind=metric: query metric chuẩn (sessions, engagedSessions, keyEvents...)
    có thể scope bằng filter pagePath/eventName.
  - kind=event : query metric eventCount + dimension_filter eventName=<value>.
  - revenue    : metric purchaseRevenue, scope theo event hoặc filter của feature.

Chống sai số:
  - Map có nhiều feature: mọi metric step phải có filter, nếu không metric toàn
    property sẽ bị nhân bản cho từng feature.
  - Revenue chỉ ghi khi scope được về feature; scope trùng giữa các feature bị chặn.
  - Ingest theo range là replace idempotent: xóa đúng range của feature trước khi ghi.
  - Không ingest vào DB sample; dataset_mode chỉ chuyển 'real' khi có dữ liệu.

Usage:
    ./.venv/bin/python packs/web-analytics/ingest_ga4_api.py --start 2026-11-01 --end 2026-11-15
    ./.venv/bin/python packs/web-analytics/ingest_ga4_api.py --days 14
"""

import argparse
import os
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

from _ingest_common import ensure_not_sample, mark_source_real

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
DEFAULT_MAP = WS_ROOT / "ga4_event_map.yaml"

SCOPE = "https://www.googleapis.com/auth/analytics.readonly"
STEP_COLUMNS = ("visits", "engagements", "conversions", "value_events")
MATCH_TYPES = ("exact", "contains", "begins_with", "ends_with")


def _event_filter(event_name: str) -> dict:
    return {
        "dimension": "eventName",
        "value": event_name,
        "match": "exact",
        "case_sensitive": False,
    }


def _normalize_filter(raw, context: str) -> dict:
    if not isinstance(raw, dict):
        raise ValueError(f"{context}: filter phải là mapping với dimension/value/match.")
    dimension = str(raw.get("dimension") or "").strip()
    value = str(raw.get("value") or "").strip()
    if not dimension or not value:
        raise ValueError(f"{context}: filter thiếu dimension hoặc value.")
    match = str(raw.get("match") or "exact").strip().lower()
    if match not in MATCH_TYPES:
        raise ValueError(
            f"{context}: match '{match}' không hợp lệ. Dùng: {', '.join(MATCH_TYPES)}.")
    return {
        "dimension": dimension,
        "value": value,
        "match": match,
        "case_sensitive": bool(raw.get("case_sensitive", False)),
    }


def _parse_step(column: str, spec, context: str) -> dict:
    if isinstance(spec, str):
        spec = {"kind": "event", "value": spec}
    if not isinstance(spec, dict):
        raise ValueError(f"{context}: step phải là mapping hoặc tên event.")
    kind = str(spec.get("kind") or "event").strip().lower()
    if kind not in ("metric", "event"):
        raise ValueError(f"{context}: kind '{kind}' không hợp lệ. Dùng metric hoặc event.")
    value = str(spec.get("value") or "").strip()
    if not value:
        raise ValueError(f"{context}: thiếu value.")

    filters = []
    if spec.get("filter"):
        filters.append(_normalize_filter(spec["filter"], context))

    if kind == "event":
        if spec.get("event"):
            raise ValueError(
                f"{context}: kind=event đã dùng value làm eventName, bỏ field 'event'.")
        filters.append(_event_filter(value))
        metric = "eventCount"
    else:
        metric = value
        if spec.get("event"):
            filters.append(_event_filter(str(spec["event"]).strip()))

    return {"column": column, "kind": kind, "metric": metric, "filters": filters}


def _parse_revenue(feat: dict, default_metric: str, context: str):
    rev = feat.get("revenue")
    if rev in (None, False):
        return None
    if isinstance(rev, dict):
        metric = str(rev.get("metric") or default_metric).strip()
        if not metric:
            raise ValueError(f"{context}.revenue: thiếu metric.")
        filters = []
        if rev.get("event"):
            filters.append(_event_filter(str(rev["event"]).strip()))
        if rev.get("filter"):
            filters.append(_normalize_filter(rev["filter"], f"{context}.revenue"))
        return {"metric": metric, "filters": filters}
    if rev is True:
        filters = []
        value_step = (feat.get("steps") or {}).get("value_events") or {}
        if (isinstance(value_step, dict)
                and str(value_step.get("kind") or "event").lower() == "event"
                and value_step.get("value")):
            filters.append(_event_filter(str(value_step["value"]).strip()))
        return {"metric": default_metric, "filters": filters}
    raise ValueError(f"{context}.revenue: chỉ nhận true/false hoặc mapping.")


def validate_features(features, revenue_metric: str):
    """Chuẩn hóa và validate event map trước khi gọi API.

    Trả list feature đã chuẩn hóa. Raise ValueError nếu map có cấu hình
    có thể gây nhân bản số liệu.
    """
    if not isinstance(features, list) or not features:
        raise ValueError("Event map không có 'features' nào.")

    normalized = []
    seen_ids = set()
    revenue_scopes = {}

    for index, feat in enumerate(features, 1):
        if not isinstance(feat, dict):
            raise ValueError(f"features[{index}] phải là mapping.")
        fid = str(feat.get("feature_id") or "").strip()
        if not fid:
            raise ValueError(f"features[{index}] thiếu feature_id.")
        if fid in seen_ids:
            raise ValueError(f"feature_id bị trùng: {fid}.")
        seen_ids.add(fid)

        raw_steps = feat.get("steps") or {}
        if not isinstance(raw_steps, dict):
            raise ValueError(f"{fid}.steps phải là mapping.")
        unknown = sorted(set(raw_steps) - set(STEP_COLUMNS))
        if unknown:
            raise ValueError(
                f"{fid}.steps có bước không hợp lệ: {unknown}. Dùng: {list(STEP_COLUMNS)}.")

        steps = []
        for column in STEP_COLUMNS:
            if column not in raw_steps:
                continue
            step = _parse_step(column, raw_steps[column], f"{fid}.{column}")
            if len(features) > 1 and step["kind"] == "metric" and not step["filters"]:
                raise ValueError(
                    f"{fid}.{column}: metric '{step['metric']}' không có filter. "
                    "Map có nhiều feature nên metric toàn property sẽ bị nhân bản. "
                    "Thêm filter (ví dụ pagePath) hoặc tách map riêng cho từng feature.")
            steps.append(step)

        if not steps:
            raise ValueError(f"{fid}.steps rỗng.")

        revenue = _parse_revenue(feat, revenue_metric, fid)
        if revenue:
            if len(features) > 1 and not revenue["filters"]:
                raise ValueError(
                    f"{fid}.revenue: revenue toàn property không được gán cho từng feature. "
                    "Thêm revenue.event hoặc revenue.filter.")
            signature = (
                revenue["metric"],
                tuple(sorted(
                    (f["dimension"], f["value"], f["match"])
                    for f in revenue["filters"])),
            )
            if signature in revenue_scopes:
                raise ValueError(
                    f"{fid}.revenue trùng scope với {revenue_scopes[signature]}. "
                    "Mỗi feature phải có scope revenue riêng để tránh cộng trùng.")
            revenue_scopes[signature] = fid

        normalized.append({
            "feature_id": fid,
            "feature_name": str(feat.get("feature_name") or fid),
            "category": str(feat.get("category") or "web"),
            "zone": str(feat.get("zone") or "transformation"),
            "status": str(feat.get("status") or "active"),
            "steps": steps,
            "revenue": revenue,
        })

    return normalized


def load_map(map_path: Path):
    if not map_path.is_file():
        print(f"[!] Không thấy event map: {map_path}")
        print(f"    Copy mẫu: cp packs/web-analytics/ga4_event_map.example.yaml {map_path}")
        print(f"    rồi điền feature/event của dự án.")
        sys.exit(1)
    try:
        import yaml
    except ImportError:
        print("[!] Thiếu pyyaml. Chạy ./setup.sh trước.")
        sys.exit(1)
    data = yaml.safe_load(map_path.read_text(encoding="utf-8"))
    features = data.get("features") or []
    revenue_metric = str(data.get("revenue_metric") or "purchaseRevenue").strip()
    try:
        return validate_features(features, revenue_metric), revenue_metric
    except ValueError as e:
        print(f"[!] Event map không hợp lệ: {e}")
        sys.exit(1)


def build_client():
    try:
        import yaml  # noqa: F401 - đảm bảo env sẵn sàng
        from google.analytics.data_v1beta import BetaAnalyticsDataClient
        from google.oauth2 import service_account
    except ImportError as e:
        print(f"[!] Thiếu thư viện Google. Chạy: ./.venv/bin/pip install google-analytics-data google-auth")
        print(f"    Chi tiết: {e}")
        sys.exit(1)

    prop_id = os.environ.get("GA4_PROPERTY_ID", "").strip()
    if not prop_id:
        print("[!] Thiếu env GA4_PROPERTY_ID (Property ID dạng số).")
        sys.exit(1)

    cred_path = os.environ.get("GA4_CREDENTIALS_PATH") or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if not cred_path or not Path(cred_path).is_file():
        print("[!] Thiếu credentials. Set GA4_CREDENTIALS_PATH hoặc GOOGLE_APPLICATION_CREDENTIALS")
        print("    trỏ tới file service account JSON (KHÔNG commit file này).")
        sys.exit(1)

    creds = service_account.Credentials.from_service_account_file(cred_path, scopes=[SCOPE])
    return BetaAnalyticsDataClient(credentials=creds), prop_id


def run_daily(client, prop_id, start: str, end: str, metric: str, filters=None):
    """Query GA4 Data API, trả dict {YYYY-MM-DD: value} cho 1 metric."""
    from google.analytics.data_v1beta.types import (
        DateRange, Dimension, Metric, RunReportRequest, Filter, FilterExpression,
        FilterExpressionList,
    )

    request = RunReportRequest(
        property=f"properties/{prop_id}",
        dimensions=[Dimension(name="date")],
        metrics=[Metric(name=metric)],
        date_ranges=[DateRange(start_date=start, end_date=end)],
    )

    expressions = []
    for f in filters or []:
        match_type = getattr(Filter.StringFilter.MatchType, f["match"].upper())
        expressions.append(FilterExpression(filter=Filter(
            field_name=f["dimension"],
            string_filter=Filter.StringFilter(
                value=f["value"],
                match_type=match_type,
                case_sensitive=f.get("case_sensitive", False),
            ),
        )))
    if len(expressions) == 1:
        request.dimension_filter = expressions[0]
    elif expressions:
        request.dimension_filter = FilterExpression(
            and_group=FilterExpressionList(expressions=expressions))

    resp = client.run_report(request)
    out = {}
    for row in resp.rows:
        d = row.dimension_values[0].value  # YYYYMMDD
        try:
            key = f"{d[0:4]}-{d[4:6]}-{d[6:8]}"
        except Exception:
            continue
        out[key] = float(row.metric_values[0].value or 0)
    return out


def count_funnel_violations(rows) -> int:
    """Đếm số ngày có bước sau lớn hơn bước trước (dấu hiệu trộn đơn vị đo)."""
    bad = 0
    for row in rows:
        _, _, s1, s2, s3, _, _ = row
        if s1 and s2 > s1:
            bad += 1
        elif s2 and s3 > s2:
            bad += 1
    return bad


def ingest(start: str, end: str, map_path: Path) -> int:
    if start > end:
        print(f"[!] --start ({start}) phải trước hoặc bằng --end ({end}).")
        return 1
    if not DB_PATH.exists():
        print("[!] Chưa có DB. Chạy ./setup.sh trước.")
        return 1

    conn = sqlite3.connect(DB_PATH)
    if not ensure_not_sample(conn):
        conn.close()
        return 1

    features, revenue_metric = load_map(map_path)
    client, prop_id = build_client()

    today = date.today().isoformat()
    total_rows = 0

    for feat in features:
        fid = feat["feature_id"]
        daily = {}  # date -> [s1,s2,s3,s4,rev]

        mixed_basis = len({step["kind"] for step in feat["steps"]}) > 1
        if mixed_basis:
            print(f"[!] {fid}: phễu trộn metric-level và event-level. "
                  "CVR có thể vượt 100%; đọc kèm cảnh báo.")

        for step in feat["steps"]:
            values = run_daily(
                client, prop_id, start, end, step["metric"], step["filters"])
            index = STEP_COLUMNS.index(step["column"])
            for d, v in values.items():
                daily.setdefault(d, [0, 0, 0, 0, 0.0])[index] = float(v) if index == 2 else int(v)

        rev_map = {}
        if feat["revenue"]:
            rev_map = run_daily(
                client, prop_id, start, end,
                feat["revenue"]["metric"], feat["revenue"]["filters"])

        rows = []
        for d, vals in daily.items():
            rows.append((d, fid, vals[0], vals[1], vals[2], vals[3],
                         rev_map.get(d, 0.0)))
        for d, rev in rev_map.items():
            if d not in daily:
                rows.append((d, fid, 0, 0, 0, 0, rev))

        with conn:
            conn.execute(
                "INSERT OR IGNORE INTO dim_features "
                "(feature_id, feature_name, category, zone, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (fid, feat["feature_name"], feat["category"],
                 feat["zone"], feat["status"], today))
            # Replace idempotent: xóa đúng range trước khi ghi, tránh sót dòng cũ
            # khi API không trả về một ngày nào đó ở lần ingest mới.
            conn.execute(
                "DELETE FROM fact_funnel_daily "
                "WHERE feature_id = ? AND date BETWEEN ? AND ?",
                (fid, start, end))
            if rows:
                conn.executemany(
                    "INSERT INTO fact_funnel_daily "
                    "(date, feature_id, step_1_visits, step_2_engagements, "
                    " step_3_conversions, step_4_value_events, revenue_vnd) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)

        violations = count_funnel_violations(rows)
        if violations:
            print(f"[!] {fid}: {violations} ngày có bước sau lớn hơn bước trước. "
                  "Kiểm tra lại map event hoặc đơn vị đo.")
        total_rows += len(rows)
        print(f"  [+] {fid}: {len(rows)} ngày dữ liệu")

    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('ga4_source', 'api')")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('ga4_last_range', ?)",
            (f"{start}/{end}",))
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES "
            "('last_ingest_attempt_at', datetime('now'))")
        if total_rows > 0:
            mark_source_real(conn, "ga4", adapter="ingest_ga4_api",
                             date_from=str(start), date_to=str(end),
                             rows_upserted=total_rows)
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES "
                "('last_ingest_at', datetime('now'))")
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES "
                "('dataset_mode', 'real')")
    conn.close()

    if total_rows > 0:
        print(f"[+] Hoàn tất: {total_rows} bản ghi -> dataset_mode='real'")
    else:
        print("[!] Không có bản ghi nào. Giữ nguyên dataset_mode hiện tại.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest GA4 Data API -> fact_funnel_daily")
    parser.add_argument("--start", help="Start date YYYY-MM-DD")
    parser.add_argument("--end", help="End date YYYY-MM-DD")
    parser.add_argument("--days", type=int, help="Số ngày gần nhất (ghi đè --start/--end)")
    parser.add_argument("--map", default=str(DEFAULT_MAP), help="Đường dẫn event map YAML")
    args = parser.parse_args()

    if args.days is not None:
        if args.days < 1:
            print("[!] --days phải >= 1.")
            return 1
        end = date.today()
        start = end - timedelta(days=args.days - 1)
    elif args.start and args.end:
        try:
            start = date.fromisoformat(args.start)
            end = date.fromisoformat(args.end)
        except ValueError:
            print("[!] Ngày phải đúng định dạng YYYY-MM-DD.")
            return 1
    else:
        print("[!] Cần --start/--end hoặc --days N")
        return 1

    return ingest(start.isoformat(), end.isoformat(), Path(args.map))


if __name__ == "__main__":
    sys.exit(main())
