#!/usr/bin/env python3
"""
Nạp dữ liệu Meta Marketing API Insights (read-only) vào bảng fact_ads_daily.

Yêu cầu biến môi trường:
  - META_ACCESS_TOKEN    : System User Token có quyền ads_read
  - META_AD_ACCOUNT_ID   : Ad Account ID dạng act_123456789 (hoặc đọc từ config.yaml)

Usage:
    ./.venv/bin/python packs/meta-ads/ingest_meta_ads_api.py --days 30
"""

import argparse
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import yaml

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
CONFIG_PATH = REPO_ROOT / "config.yaml"
GRAPH_VERSION = "v21.0"

sys.path.insert(0, str(REPO_ROOT / "packs" / "web-analytics"))
sys.path.insert(0, str(REPO_ROOT / "scripts" / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ingest_common import ensure_not_sample  # noqa: E402
from ingest_meta_ads_csv import upsert_ads_rows  # noqa: E402
from secrets_vault import get_secret  # noqa: E402


def _load_account_from_config() -> tuple[str, str]:
    if not CONFIG_PATH.is_file():
        return "", "VND"
    try:
        cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
        ma = (cfg.get("data_sources") or {}).get("meta_ads") or {}
        acc = str(ma.get("ad_account_id") or "")
        if "{{" in acc:
            acc = ""
        cur = str(((cfg.get("data_sources") or {}).get("ga4") or {}).get("currency") or "VND")
        if "{{" in cur or not cur:
            cur = "VND"
        return acc, cur
    except Exception:
        return "", "VND"


def _extract_purchase(actions: list, action_values: list) -> tuple[float, float]:
    conv = 0
    rev = 0.0
    purchase_types = ("purchase", "offsite_conversion.fb_pixel_purchase", "omni_purchase")
    for item in actions or []:
        if item.get("action_type") in purchase_types:
            conv = max(conv, float(item.get("value", 0)))
    for item in action_values or []:
        if item.get("action_type") in purchase_types:
            rev = max(rev, float(item.get("value", 0)))
    return conv, rev


def fetch_insights(token: str, account_id: str, days: int, currency: str) -> list[dict]:
    """Gọi Meta Graph API Insights (level=adset, time_increment=1) có retry khi 429."""
    if not account_id.startswith("act_"):
        account_id = f"act_{account_id}"

    until = datetime.utcnow().date()
    since = until - timedelta(days=max(1, days))
    params = urllib.parse.urlencode({
        "access_token": token,
        "level": "adset",
        "time_increment": 1,
        "time_range": json.dumps({"since": since.isoformat(), "until": until.isoformat()}),
        "fields": "date_start,campaign_id,campaign_name,adset_id,adset_name,spend,impressions,clicks,reach,actions,action_values",
        "limit": 200,
    })
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{account_id}/insights?{params}"
    rows = []

    while url:
        payload = None
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=30) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 2:
                    time.sleep(5 * (attempt + 1))
                    continue
                body = e.read().decode("utf-8", errors="ignore")
                raise RuntimeError(f"Meta API HTTP {e.code}: {body[:300]}") from e

        for item in (payload or {}).get("data", []):
            conv, rev = _extract_purchase(item.get("actions"), item.get("action_values"))
            rows.append({
                "date": item.get("date_start", ""),
                "source": "meta_ads",
                "account_id": account_id,
                "campaign_id": item.get("campaign_id", ""),
                "campaign_name": item.get("campaign_name", ""),
                "adset_id": item.get("adset_id", ""),
                "adset_name": item.get("adset_name", ""),
                "spend": float(item.get("spend") or 0),
                "currency": currency,
                "impressions": int(item.get("impressions") or 0),
                "clicks": int(item.get("clicks") or 0),
                "reach": int(item.get("reach") or 0),
                "conversions": conv,
                "reported_revenue": rev,
            })
        url = ((payload or {}).get("paging") or {}).get("next")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest Meta Ads Insights API into fact_ads_daily")
    parser.add_argument("--days", type=int, default=30, help="Số ngày gần nhất cần kéo (mặc định 30)")
    parser.add_argument("--account-id", default="", help="Override META_AD_ACCOUNT_ID")
    parser.add_argument("--db", default=str(DB_PATH), help="Đường dẫn analytics.sqlite")
    args = parser.parse_args()

    token = (os.environ.get("META_ACCESS_TOKEN", "") or get_secret("META_ACCESS_TOKEN") or "").strip()
    cfg_acc, currency = _load_account_from_config()
    account_id = (
        args.account_id
        or os.environ.get("META_AD_ACCOUNT_ID", "")
        or get_secret("META_AD_ACCOUNT_ID")
        or cfg_acc
    ).strip()

    if not token:
        print("[!] Thiếu biến môi trường META_ACCESS_TOKEN (System User Token quyền ads_read).")
        return 1
    if not account_id:
        print("[!] Thiếu META_AD_ACCOUNT_ID (vd: act_123456789).")
        return 1

    db_path = Path(args.db)
    if not db_path.is_file():
        print(f"[!] Chưa có database tại {db_path}. Chạy ./setup.sh trước.")
        return 1

    conn = sqlite3.connect(db_path)
    try:
        if not ensure_not_sample(conn):
            return 1
        rows = fetch_insights(token, account_id, args.days, currency)
        count = upsert_ads_rows(conn, rows, adapter="ingest_meta_ads_api")
        conn.commit()
        print(f"[+] Đã nạp {count} dòng Meta Ads Insights vào fact_ads_daily.")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
