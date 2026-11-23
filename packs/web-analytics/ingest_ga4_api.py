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
    không filter event.
  - kind=event : query metric eventCount + dimension_filter eventName=<value>.
  - revenue    : metric purchaseRevenue (tổng revenue các purchase event).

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

REPO_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
DEFAULT_MAP = Path(__file__).resolve().parent / "ga4_event_map.yaml"

SCOPE = "https://www.googleapis.com/auth/analytics.readonly"
METRIC_STEPS = ("visits", "engagements", "conversions", "value_events")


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
    if not features:
        print(f"[!] Event map {map_path} không có 'features' nào.")
        sys.exit(1)
    revenue_metric = data.get("revenue_metric", "purchaseRevenue")
    return features, revenue_metric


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


def run_daily(client, prop_id, start: str, end: str, metrics, event_name=None):
    """Query GA4 Data API, trả dict {YYYY-MM-DD: value} cho 1 metric."""
    from google.analytics.data_v1beta.types import (
        DateRange, Dimension, Metric, RunReportRequest, Filter, FilterExpression,
    )

    request = RunReportRequest(
        property=f"properties/{prop_id}",
        dimensions=[Dimension(name="date")],
        metrics=[Metric(name=m) for m in metrics],
        date_ranges=[DateRange(start_date=start, end_date=end)],
    )
    if event_name:
        request.dimension_filter = FilterExpression(
            filter=Filter(
                field_name="eventName",
                string_filter=Filter.StringFilter(
                    value=event_name,
                    match_type=Filter.StringFilter.MatchType.EXACT,
                ),
            )
        )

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


def ingest(start: str, end: str, map_path: Path) -> int:
    features, revenue_metric = load_map(map_path)
    client, prop_id = build_client()

    if not DB_PATH.exists():
        print("[!] Chưa có DB. Chạy ./setup.sh trước.")
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)
    today = date.today().isoformat()
    total_rows = 0

    for feat in features:
        fid = feat["feature_id"]
        steps = feat.get("steps") or {}
        daily = {}  # date -> [s1,s2,s3,s4,rev]

        # Bước metric chuẩn (không filter event)
        metric_steps = {}
        event_steps = {}
        for col in METRIC_STEPS:
            spec = steps.get(col) or {}
            kind = spec.get("kind", "event")
            value = spec.get("value")
            if not value:
                continue
            (metric_steps if kind == "metric" else event_steps)[col] = value

        # Gom các metric chuẩn vào 1 query nếu cùng metric name? Đơn giản: query từng metric.
        for col, metric_name in metric_steps.items():
            for d, v in run_daily(client, prop_id, start, end, [metric_name]).items():
                daily.setdefault(d, [0, 0, 0, 0, 0.0])[METRIC_STEPS.index(col)] = int(v)

        # Event steps: eventCount filter theo eventName
        for col, event_name in event_steps.items():
            for d, v in run_daily(client, prop_id, start, end, ["eventCount"], event_name=event_name).items():
                daily.setdefault(d, [0, 0, 0, 0, 0.0])[METRIC_STEPS.index(col)] = int(v)

        # Revenue
        rev_map = {}
        if feat.get("revenue"):
            rev_map = run_daily(client, prop_id, start, end, [revenue_metric])
        elif revenue_metric:
            rev_map = run_daily(client, prop_id, start, end, [revenue_metric])

        rows = []
        for d, vals in daily.items():
            rev = rev_map.get(d, 0.0)
            rows.append((d, fid, vals[0], vals[1], vals[2], vals[3], rev))
        # Ngày chỉ có revenue cũng cần ghi
        for d, rev in rev_map.items():
            if d not in daily:
                rows.append((d, fid, 0, 0, 0, 0, rev))

        with conn:
            conn.execute(
                "INSERT OR IGNORE INTO dim_features "
                "(feature_id, feature_name, category, zone, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (fid, feat.get("feature_name", fid), feat.get("category", "web"),
                 feat.get("zone", "transformation"), feat.get("status", "active"), today))
            conn.executemany(
                "INSERT OR REPLACE INTO fact_funnel_daily "
                "(date, feature_id, step_1_visits, step_2_engagements, "
                " step_3_conversions, step_4_value_events, revenue_vnd) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
        total_rows += len(rows)
        print(f"  [+] {fid}: {len(rows)} ngày dữ liệu")

    with conn:
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('dataset_mode', 'real')")
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('last_ingest_at', datetime('now'))")
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('ga4_source', 'api')")
    conn.close()

    print(f"[+] Hoàn tất: {total_rows} bản ghi -> dataset_mode='real'")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest GA4 Data API -> fact_funnel_daily")
    parser.add_argument("--start", help="Start date YYYY-MM-DD")
    parser.add_argument("--end", help="End date YYYY-MM-DD")
    parser.add_argument("--days", type=int, help="Số ngày gần nhất (ghi đè --start/--end)")
    parser.add_argument("--map", default=str(DEFAULT_MAP), help="Đường dẫn event map YAML")
    args = parser.parse_args()

    if args.days:
        end = date.today()
        start = end - timedelta(days=args.days - 1)
    elif args.start and args.end:
        start = date.fromisoformat(args.start)
        end = date.fromisoformat(args.end)
    else:
        print("[!] Cần --start/--end hoặc --days N")
        sys.exit(1)

    return ingest(start.isoformat(), end.isoformat(), Path(args.map))


if __name__ == "__main__":
    sys.exit(main())
