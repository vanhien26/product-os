#!/usr/bin/env python3
"""Read-only first report guidance and source health; scan action queue."""

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import yaml

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
ROOT = WS_ROOT
DB = ROOT / "07_ANALYTICS/data/analytics.sqlite"
SCAN = ROOT / "reports/web_scan.json"
QUEUE = ROOT / "reports/action_queue.json"

SOURCES = {
    "ga4": ("fact_funnel_daily", "ga4", "product-os ingest ga4 --days 30"),
    "gsc": ("fact_search_daily", "gsc", "product-os ingest gsc --days 30"),
    "meta_ads": ("fact_ads_daily", "meta_ads", "product-os ingest meta-ads --days 30"),
    "google_ads": ("fact_ads_daily", "google_ads", "product-os ingest google-ads --days 30"),
    "bing_webmaster": ("fact_ai_citations", "bing_ai_performance", "product-os ingest ai-citations-csv <file.csv>"),
    "clarity": ("fact_ai_citations", "clarity_ai_visibility", "product-os ingest ai-citations-csv <file.csv>"),
}


def configured(value):
    return value is not None and "{{" not in str(value)


def health(root=ROOT, db=DB):
    cfg = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8")) or {}
    template = "{{" in (root / "config.yaml").read_text(encoding="utf-8")
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True) if db.is_file() else None
    try:
        try:
            meta = dict(conn.execute("SELECT key,value FROM meta")) if conn else {}
        except sqlite3.Error:
            meta = {}
        result = []
        for name, (table, key, command) in SOURCES.items():
            conf = (cfg.get("data_sources") or {}).get(name) or {}
            enabled = str(conf.get("enabled", "")).lower() == "true"
            if template or not configured(conf.get("enabled")):
                state, reason = "template", "Điền config.yaml qua product-os intake"
            elif not enabled:
                state, reason = "disabled", "Nguồn chưa bật trong config.yaml"
            else:
                try:
                    if name in ("bing_webmaster", "clarity"):
                        rows = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE source=?", (key,)).fetchone()[0] if conn else 0
                    else:
                        rows = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] if conn else 0
                except sqlite3.Error:
                    rows = 0
                mode = meta.get(f"{key}_dataset_mode")
                stamp = meta.get(f"{key}_last_ingest_at")
                if meta.get("dataset_mode") == "sample":
                    state, reason = "sample", "Dữ liệu mẫu; không dùng để kết luận"
                elif not rows or mode != "real":
                    state, reason = "missing", "Chưa có bản ghi thật được xác nhận cho nguồn này"
                else:
                    try:
                        age = (datetime.now(timezone.utc) - datetime.fromisoformat(stamp.replace(" ", "T")).replace(tzinfo=timezone.utc)).days
                    except (AttributeError, ValueError):
                        age = None
                    if age is None or age > 7:
                        state, reason = "stale", "Lần nạp gần nhất quá 7 ngày hoặc chưa rõ thời điểm"
                    else:
                        state, reason = "ready", "Có bản ghi thật và lần nạp gần đây"
            result.append({"source": name, "state": state, "reason": reason, "next": command if state in ("missing", "stale") else "product-os intake" if state == "template" else ""})
        for name, field in (("gtm", "container_id"), ("mcp", "server")):
            conf = (cfg.get("data_sources") or {}).get(name) or {}
            state = "template" if template else "disabled" if str(conf.get("enabled", "")).lower() != "true" else "configured" if configured(conf.get(field)) and conf.get(field) else "missing"
            result.append({"source": name, "state": state, "reason": "Cấu hình đã khai báo; chưa xác nhận kết nối" if state == "configured" else "Kiểm tra config.yaml và quyền truy cập", "next": "product-os doctor" if state == "missing" else ""})
        return result
    finally:
        if conn:
            conn.close()


def queue_from_scan(scan):
    findings = scan.get("issues", [])
    unique = {}
    for issue in findings:
        key = (issue.get("code"), issue.get("url"))
        if not all(key) or key in unique:
            continue
        unique[key] = {"code": key[0], "url": key[1], "severity": issue.get("severity", "review"),
                       "evidence": issue.get("evidence", ""), "suggested_fix": issue.get("suggested_fix", ""),
                       "status": "needs_review", "owner": None, "review_date": None,
                       "missing_evidence": "Đối chiếu GSC/GA4 cùng kỳ và xác nhận nguyên nhân trước khi dự báo tác động"}
    order = {"high": 0, "medium": 1, "low": 2, "review": 3}
    return sorted(unique.values(), key=lambda x: (order.get(x["severity"], 4), x["url"], x["code"]))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=("first-report", "health", "actions"))
    p.add_argument("--scan", type=Path, default=SCAN)
    p.add_argument("--out", type=Path, default=QUEUE)
    args = p.parse_args()
    if args.command in ("first-report", "health"):
        states = health()
        print("Sức khỏe nguồn dữ liệu:")
        for item in states:
            print(f"  {item['source']}: {item['state']} - {item['reason']}")
            if item["next"]:
                print(f"    Tiếp theo: {item['next']}")
        if args.command == "first-report":
            print("\nĐường tới báo cáo đầu tiên:")
            steps = ("product-os setup", "product-os intake", "product-os doctor",
                     "product-os ingest gtm <container.json> rồi review ga4_event_map.yaml",
                     "product-os ingest ga4 --days 30 và product-os ingest gsc --days 30",
                     "product-os scan --url <website_url>", "product-os review-web", "product-os dashboard")
            for i, step in enumerate(steps, 1):
                print(f"  {i}. {step}")
            print("Chỉ dùng báo cáo để ra quyết định khi nguồn liên quan ở trạng thái ready.")
        return 0
    if not args.scan.is_file():
        p.error(f"Chưa có scan JSON: {args.scan}. Chạy product-os scan trước.")
    scan = json.loads(args.scan.read_text(encoding="utf-8"))
    items = queue_from_scan(scan)
    if args.out.is_file():
        try:
            previous = json.loads(args.out.read_text(encoding="utf-8"))
            if previous.get("website_url") == scan.get("website_url"):
                saved = {(item.get("code"), item.get("url")): item for item in previous.get("items", [])}
                for item in items:
                    old = saved.get((item["code"], item["url"]), {})
                    for field in ("status", "owner", "review_date"):
                        if field in old:
                            item[field] = old[field]
        except (OSError, ValueError, TypeError):
            pass
    payload = {"website_url": scan.get("website_url"), "scanned_at": scan.get("scanned_at"),
               "scope": "Chỉ các URL trong mẫu scan; chưa xếp hạng theo tác động kinh doanh", "items": items}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Đã ghi {len(items)} phát hiện vào {args.out}")
    print("Bổ sung owner, review_date, baseline và target trước khi dùng product-os decide --add.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
