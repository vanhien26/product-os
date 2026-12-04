#!/usr/bin/env python3
"""
Nạp dữ liệu Google Ads API (GAQL qua REST searchStream) vào bảng fact_ads_daily.

Xác thực: Application Default Credentials (ADC) với scope adwords.
  - User credential: `gcloud auth application-default login \
      --scopes=https://www.googleapis.com/auth/adwords,https://www.googleapis.com/auth/cloud-platform`
  - Service account: set GOOGLE_APPLICATION_CREDENTIALS=/path/to/sa.json

Biến môi trường / config:
  - GOOGLE_ADS_CUSTOMER_ID   : Customer ID tài khoản ads (vd: 123-456-7890)
  - GOOGLE_ADS_LOGIN_CUSTOMER_ID : Customer ID của MCC nếu truy cập qua Manager Account
  - GOOGLE_ADS_API_VERSION   : mặc định v26 (mới nhất tại thời điểm viết)

Lưu ý: với source='google_ads', cột adset_id/adset_name trong fact_ads_daily
mang giá trị Ad Group ID/Name.

Usage:
    ./.venv/bin/python packs/google-ads/ingest_google_ads_api.py --days 30
"""

import argparse
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import yaml

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
CONFIG_PATH = REPO_ROOT / "config.yaml"
API_BASE = "https://googleads.googleapis.com"
ADWORDS_SCOPE = "https://www.googleapis.com/auth/adwords"
DEFAULT_API_VERSION = "v26"

sys.path.insert(0, str(REPO_ROOT / "packs" / "web-analytics"))
sys.path.insert(0, str(REPO_ROOT / "scripts" / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ingest_common import ensure_not_sample  # noqa: E402
from ingest_google_ads_csv import upsert_ads_rows  # noqa: E402
from secrets_vault import get_secret  # noqa: E402


def _digits(customer_id: str) -> str:
    return "".join(ch for ch in customer_id if ch.isdigit())


def _load_config() -> tuple[str, str, str]:
    """Trả về (customer_id, login_customer_id, currency) từ config.yaml."""
    if not CONFIG_PATH.is_file():
        return "", "", "VND"
    try:
        cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
        ga = (cfg.get("data_sources") or {}).get("google_ads") or {}
        cid = str(ga.get("customer_id") or "")
        if "{{" in cid:
            cid = ""
        lcid = str(ga.get("login_customer_id") or "")
        if "{{" in lcid:
            lcid = ""
        cur = str(((cfg.get("data_sources") or {}).get("ga4") or {}).get("currency") or "VND")
        if "{{" in cur or not cur:
            cur = "VND"
        return cid, lcid, cur
    except Exception:
        return "", "", "VND"


def _adc_token() -> str:
    """Lấy access token từ Application Default Credentials."""
    import google.auth
    from google.auth.transport.requests import Request

    creds, _project = google.auth.default(scopes=[ADWORDS_SCOPE])
    if not creds.valid:
        creds.refresh(Request())
    return creds.token


def _gaql(customer_id: str, days: int) -> str:
    until = datetime.utcnow().date()
    since = until - timedelta(days=max(1, days))
    return f"""
SELECT
  segments.date,
  campaign.id,
  campaign.name,
  ad_group.id,
  ad_group.name,
  metrics.impressions,
  metrics.clicks,
  metrics.cost_micros,
  metrics.conversions,
  metrics.conversions_value
FROM ad_group
WHERE segments.date BETWEEN '{since.isoformat()}' AND '{until.isoformat()}'
"""


def fetch_insights(customer_id: str, login_customer_id: str, days: int) -> list[dict]:
    """Gọi Google Ads API searchStream, trả về list row chuẩn hóa."""
    version = os.environ.get("GOOGLE_ADS_API_VERSION", DEFAULT_API_VERSION).strip() or DEFAULT_API_VERSION
    cid = _digits(customer_id)
    if not cid:
        raise RuntimeError("Thiếu Google Ads Customer ID")

    token = _adc_token()
    url = f"{API_BASE}/{version}/customers/{cid}/googleAds:searchStream"
    body = json.dumps({"query": _gaql(cid, days)}).encode("utf-8")

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    dev_token = os.environ.get("GOOGLE_ADS_DEVELOPER_TOKEN", "").strip()
    if dev_token:
        headers["developer-token"] = dev_token
    lcid = _digits(login_customer_id or "")
    if lcid:
        headers["login-customer-id"] = lcid

    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Google Ads API HTTP {e.code}: {detail[:400]}") from e

    rows = []
    for batch in payload or []:
        for item in (batch or {}).get("results", []):
            seg = item.get("segments") or {}
            camp = item.get("campaign") or {}
            adgroup = item.get("adGroup") or {}
            metrics = item.get("metrics") or {}
            rows.append({
                "date": (seg.get("date") or "").strip(),
                "source": "google_ads",
                "account_id": cid,
                "campaign_id": str(camp.get("id") or ""),
                "campaign_name": (camp.get("name") or "").strip(),
                "adset_id": str(adgroup.get("id") or ""),
                "adset_name": (adgroup.get("name") or "").strip(),
                "spend": float(metrics.get("costMicros") or 0) / 1_000_000,
                "currency": "",  # gán sau theo config
                "impressions": int(metrics.get("impressions") or 0),
                "clicks": int(metrics.get("clicks") or 0),
                "reach": 0,
                "conversions": float(metrics.get("conversions") or 0),
                "reported_revenue": float(metrics.get("conversionsValue") or 0),
            })
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest Google Ads API (GAQL) into fact_ads_daily")
    parser.add_argument("--days", type=int, default=30, help="Số ngày gần nhất cần kéo (mặc định 30)")
    parser.add_argument("--customer-id", default="", help="Override GOOGLE_ADS_CUSTOMER_ID")
    parser.add_argument("--login-customer-id", default="", help="Override GOOGLE_ADS_LOGIN_CUSTOMER_ID (MCC)")
    parser.add_argument("--db", default=str(DB_PATH), help="Đường dẫn analytics.sqlite")
    args = parser.parse_args()

    cfg_cid, cfg_lcid, currency = _load_config()
    customer_id = (
        args.customer_id
        or os.environ.get("GOOGLE_ADS_CUSTOMER_ID", "")
        or get_secret("GOOGLE_ADS_CUSTOMER_ID")
        or cfg_cid
    ).strip()
    login_customer_id = (
        args.login_customer_id
        or os.environ.get("GOOGLE_ADS_LOGIN_CUSTOMER_ID", "")
        or get_secret("GOOGLE_ADS_LOGIN_CUSTOMER_ID")
        or cfg_lcid
    ).strip()

    if not customer_id:
        print("[!] Thiếu Google Ads Customer ID (GOOGLE_ADS_CUSTOMER_ID hoặc config data_sources.google_ads.customer_id).")
        return 1

    db_path = Path(args.db)
    if not db_path.is_file():
        print(f"[!] Chưa có database tại {db_path}. Chạy ./setup.sh trước.")
        return 1

    conn = sqlite3.connect(db_path)
    try:
        if not ensure_not_sample(conn):
            return 1
        rows = fetch_insights(customer_id, login_customer_id, args.days)
        for r in rows:
            r["currency"] = currency
        count = upsert_ads_rows(conn, rows, adapter="ingest_google_ads_api")
        conn.commit()
        print(f"[+] Đã nạp {count} dòng Google Ads API vào fact_ads_daily.")
    except RuntimeError as e:
        print(f"[!] {e}")
        return 1
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
