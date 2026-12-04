#!/usr/bin/env python3
"""
INGEST GSC URL INSPECTION API -> fact_index_daily (pack web-analytics).

URL Inspection API trả lời câu hỏi on-page audit không trả lời được:
"Google THỰC SỰ thấy URL này thế nào?" - verdict, coverage state,
canonical Google chọn, trạng thái fetch/robots.

Yêu cầu (giống ingest_gsc_api.py):
  - Service account JSON add vào GSC property (quyền Full/Restricted)
  - Env: GSC_SITE_URL, GSC_CREDENTIALS_PATH (hoặc GOOGLE_APPLICATION_CREDENTIALS)

QUAN TRỌNG - quota: URL Inspection API chỉ ~2000 req/ngày/property.
  Chỉ inspect URL quan trọng: top pages theo GSC, trang mới publish,
  trang nghi ngờ không index. KHÔNG crawl toàn site.

Usage:
    ./.venv/bin/python packs/web-analytics/ingest_gsc_inspect.py --from-gsc --top 50
    ./.venv/bin/python packs/web-analytics/ingest_gsc_inspect.py --url https://... --url https://...
    ./.venv/bin/python packs/web-analytics/ingest_gsc_inspect.py --file urls.txt --limit 100
"""

import argparse
import json
import os
import sqlite3
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _ingest_common import ensure_not_sample, mark_source_real  # noqa: E402

DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
INSPECT_URL = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"
SLEEP_BETWEEN = 0.4


def get_credentials():
    try:
        from google.oauth2 import service_account
        import google.auth.transport.requests
    except ImportError:
        print("[!] Thiếu thư viện Google. Chạy: ./.venv/bin/pip install google-auth")
        sys.exit(1)

    site = os.environ.get("GSC_SITE_URL", "").strip()
    cred_path = os.environ.get("GSC_CREDENTIALS_PATH") or os.environ.get(
        "GOOGLE_APPLICATION_CREDENTIALS")
    if not site:
        print("[!] Thiếu env GSC_SITE_URL")
        sys.exit(1)
    if not cred_path or not Path(cred_path).is_file():
        print("[!] Thiếu credentials. Set GSC_CREDENTIALS_PATH")
        sys.exit(1)

    creds = service_account.Credentials.from_service_account_file(
        cred_path, scopes=[SCOPE])
    creds.refresh(google.auth.transport.requests.Request())
    return site, creds.token


def collect_urls(args) -> list:
    urls = [u.strip() for u in (args.url or [])]
    if args.file:
        urls += [l.strip() for l in Path(args.file)
                 .read_text(encoding="utf-8").splitlines()
                 if l.strip() and not l.startswith("#")]
    if args.from_scan:
        p = Path("reports/web_scan.json")
        if p.exists():
            for pg in json.loads(p.read_text(encoding="utf-8")).get("pages", []):
                if pg.get("status") == 200 and pg.get("url"):
                    urls.append(pg["url"])
    if args.from_gsc:
        if DB_PATH.exists():
            con = sqlite3.connect(str(DB_PATH))
            rows = con.execute(
                "SELECT page, SUM(impressions) im FROM fact_search_daily "
                "WHERE page IS NOT NULL AND page != '' GROUP BY page "
                "ORDER BY im DESC LIMIT ?", (args.top,)).fetchall()
            con.close()
            urls += [r[0] for r in rows]
        else:
            print("[!] Chưa có DB - bỏ qua --from-gsc")
    seen, out = set(), []
    for u in urls:
        if u and u not in seen:
            seen.add(u)
            out.append(u)
    return out[: args.limit]


def inspect_url(token: str, site: str, url: str) -> dict:
    body = json.dumps({"inspectionUrl": url, "siteUrl": site}).encode()
    req = urllib.request.Request(
        INSPECT_URL, data=body, method="POST",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:200]}"}
    except (OSError, ValueError) as e:
        return {"error": str(e)}


def extract(resp: dict) -> dict:
    if "error" in resp:
        return {"error": resp["error"]}
    res = (resp.get("inspectionResult") or {}).get("indexStatusResult")
    if res is None:
        return {"error": "response thiếu indexStatusResult"}
    return {
        "verdict": res.get("verdict"),
        "coverage_state": res.get("coverageState"),
        "indexing_state": res.get("indexingState"),
        "robots_txt_state": res.get("robotsTxtState"),
        "page_fetch_state": res.get("pageFetchState"),
        "google_canonical": res.get("googleCanonical"),
        "last_crawl_time": res.get("lastCrawlTime"),
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description="GSC URL Inspection -> fact_index_daily (quota ~2000/ngày)")
    ap.add_argument("--url", action="append")
    ap.add_argument("--file")
    ap.add_argument("--from-scan", action="store_true")
    ap.add_argument("--from-gsc", action="store_true")
    ap.add_argument("--top", type=int, default=50)
    ap.add_argument("--limit", type=int, default=100,
                    help="Tối đa URL inspect (quota API thấp - giữ nhỏ)")
    args = ap.parse_args()

    urls = collect_urls(args)
    if not urls:
        print("[!] Không có URL. Dùng --url/--file/--from-scan/--from-gsc")
        return 2
    if len(urls) > 200:
        print(f"[!] {len(urls)} URLs vượt quota an toàn (~2000/ngày). "
              f"Cắt còn {args.limit}.")

    site, token = get_credentials()
    today = date.today().isoformat()
    conn = sqlite3.connect(str(DB_PATH)) if DB_PATH.exists() else None
    if conn is None:
        print("[!] Chưa có DB. Chạy ./setup.sh trước.")
        return 1
    if not ensure_not_sample(conn):
        conn.close()
        return 1
    conn.execute("""CREATE TABLE IF NOT EXISTS fact_index_daily (
        date TEXT NOT NULL, url TEXT NOT NULL,
        verdict TEXT, coverage_state TEXT, indexing_state TEXT,
        robots_txt_state TEXT, page_fetch_state TEXT,
        google_canonical TEXT, last_crawl_time TEXT,
        PRIMARY KEY (date, url))""")

    rows, errors = [], 0
    for i, url in enumerate(urls):
        resp = inspect_url(token, site, url)
        info = extract(resp)
        if "error" in info:
            errors += 1
            print(f"  [!] {url}: {info['error'][:120]}")
            if "429" in info["error"] or "quota" in info["error"].lower():
                print("    [!] Quota hết - dừng.")
                break
        else:
            rows.append((today, url, info["verdict"], info["coverage_state"],
                         info["indexing_state"], info["robots_txt_state"],
                         info["page_fetch_state"], info["google_canonical"],
                         info["last_crawl_time"]))
        if i % 10 == 9:
            print(f"  ... {i + 1}/{len(urls)}")
        time.sleep(SLEEP_BETWEEN)

    with conn:
        conn.executemany(
            "INSERT OR REPLACE INTO fact_index_daily "
            "(date, url, verdict, coverage_state, indexing_state, "
            " robots_txt_state, page_fetch_state, google_canonical, last_crawl_time) "
            "VALUES (?,?,?,?,?,?,?,?,?)", rows)
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES "
            "('index_dataset_mode', 'real')")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES "
            "('index_last_run', datetime('now'))")
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES "
            "('index_inspect_count', ?)", (str(len(rows)),))
        if rows:
            mark_source_real(conn, "index", adapter="ingest_gsc_inspect",
                             rows_upserted=len(rows))

    # summary
    verdicts = {}
    for r in rows:
        verdicts[r[2] or "?"] = verdicts.get(r[2] or "?", 0) + 1
    conn.close()
    print(f"[+] {len(rows)} URLs inspected, {errors} lỗi -> fact_index_daily")
    print(f"    verdicts: {verdicts}")
    print("    verdict FAIL/PARTIAL = Google không index đầy đủ - "
          "đối chiếu coverage_state để biết lý do.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
