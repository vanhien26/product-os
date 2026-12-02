#!/usr/bin/env python3
"""check_cwv.py - Core Web Vitals audit qua PageSpeed Insights API.

Input URL lấy từ:
  - --url <url> [--url ...]           : URL chỉ định trực tiếp
  - --from-scan                      : pages trong reports/web_scan.json
  - --from-gsc [--top N]             : top pages theo impressions trong
                                       fact_search_daily (cần đã ingest GSC)
  - --file <path>                    : file text, mỗi dòng 1 URL

Output: reports/cwv.json + reports/cwv.md

Lưu ý thiết kế (xem 00_HARNESS_CORE/API_SETUP_GUIDE.md mục 4):
  - PSI API free, quota ~25k req/ngày per GCP project - strategy=both
    tính gấp đôi, chỉ dùng khi cần.
  - Field data (loadingExperience/originLoadingExperience = CrUX) sắp bị
    Google tách khỏi PSI API -> khi đó chuyển sang CrUX API riêng; script
    vẫn đọc field data nếu API còn trả.
  - Lab data (Lighthouse) là snapshot 1 lần chạy, nhiễu - KHÔNG dùng kết
    luận "CWV thật của user". Field data mới là chuẩn; trang thiếu traffic
    sẽ không có field data -> ghi rõ trong report.
  - Keyless mode đã chết (429) -> bắt buộc PSI_API_KEY.

Ngưỡng Search Essentials (field) / CWV good:
  LCP <= 2500ms | INP <= 200ms | CLS <= 0.1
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
from datetime import datetime, timezone
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT

API = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
TIMEOUT = 90
SLEEP_BETWEEN = 1.0  # lịch sự với quota

# ngưỡng "good" theo web.dev / Search Essentials
THRESHOLDS = {
    "lcp": 2500,          # ms
    "inp": 200,           # ms
    "cls": 0.1,
    "fcp": 1800,
    "ttfb": 800,
    "si": 3400,
    "tbt": 200,
}

FIELD_METRIC_MAP = {
    "largest-contentful-paint": "LARGEST_CONTENTFUL_PAINT_MS",
    "first-contentful-paint": "FIRST_CONTENTFUL_PAINT_MS",
    "cumulative-layout-shift": "CUMULATIVE_LAYOUT_SHIFT_SCORE",
    "interaction-to-next-paint": "INTERACTION_TO_NEXT_PAINT",
}

AUDIT_KEYS = {
    "lcp": "largest-contentful-paint",
    "fcp": "first-contentful-paint",
    "cls": "cumulative-layout-shift",
    "inp": "interaction-to-next-paint",
    "si": "speed-index",
    "tbt": "total-blocking-time",
    "ttfb": "server-response-time",
}


def collect_urls(args) -> list:
    urls = []
    for u in args.url or []:
        urls.append(u.strip())
    if args.file:
        for line in Path(args.file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                urls.append(line)
    if args.from_scan:
        p = Path(args.from_scan) if args.from_scan != "auto" else WS_ROOT / "reports" / "web_scan.json"
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            for pg in data.get("pages", []):
                if pg.get("status") == 200 and pg.get("url"):
                    urls.append(pg["url"])
    if args.from_gsc:
        db = Path("07_ANALYTICS/data/analytics.sqlite")
        if db.exists():
            con = sqlite3.connect(str(db))
            try:
                rows = con.execute(
                    "SELECT page, SUM(impressions) im FROM fact_search_daily "
                    "WHERE page IS NOT NULL AND page != '' GROUP BY page "
                    "ORDER BY im DESC LIMIT ?", (args.top,)).fetchall()
                urls += [r[0] for r in rows]
            except sqlite3.Error:
                pass
            finally:
                con.close()
    # dedupe giữ thứ tự
    seen, out = set(), []
    for u in urls:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def run_psi(url: str, strategy: str, key: str) -> dict:
    params = {
        "url": url,
        "key": key,
        "strategy": strategy,
        "category": "performance",
    }
    req = urllib.request.Request(f"{API}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "ProductOS-CWV/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return {"ok": True, "data": json.loads(r.read().decode("utf-8"))}
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            pass
        return {"ok": False, "error": f"HTTP {e.code}: {body}"}
    except (OSError, ValueError) as e:
        return {"ok": False, "error": str(e)}


def classify(value: float, metric: str) -> str:
    """good / needs_improvement / poor theo ngưỡng metric."""
    t = THRESHOLDS.get(metric)
    if t is None or value is None:
        return "unknown"
    if metric == "cls":
        if value <= t:
            return "good"
        return "poor" if value > 0.25 else "needs_improvement"
    if value <= t:
        return "good"
    # poor threshold ~ gấp đôi good cho ms metrics
    return "poor" if value > t * 2 else "needs_improvement"


def extract(result: dict) -> dict:
    """Tách lab metrics + field metrics từ PSI response."""
    out = {"lab": {}, "field": {}, "scores": {}}
    lr = (result.get("lighthouseResult") or {})
    cats = lr.get("categories") or {}
    perf = cats.get("performance") or {}
    out["scores"]["performance"] = round((perf.get("score") or 0) * 100)

    audits = lr.get("audits") or {}
    for metric, key in AUDIT_KEYS.items():
        a = audits.get(key) or {}
        v = a.get("numericValue")
        out["lab"][metric] = {
            "value": round(v, 1) if isinstance(v, (int, float)) else None,
            "display": a.get("displayValue"),
            "verdict": classify(v, metric) if isinstance(v, (int, float)) else "unknown",
        }

    # field data (CrUX) - sắp bị tách khỏi PSI, đọc nếu còn
    for scope_name in ("loadingExperience", "originLoadingExperience"):
        exp = result.get(scope_name) or {}
        metrics = exp.get("metrics") or {}
        for lab_key, field_key in FIELD_METRIC_MAP.items():
            fm = metrics.get(field_key) or {}
            pct = fm.get("percentile")
            cat = fm.get("category")  # FAST / AVERAGE / SLOW
            if pct is not None:
                out["field"][lab_key] = {
                    "value": pct,
                    "category": cat,
                    "scope": scope_name,
                }
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Core Web Vitals audit qua PageSpeed Insights API")
    ap.add_argument("--url", action="append", help="URL cần check (lặp được)")
    ap.add_argument("--file", help="File text, mỗi dòng 1 URL")
    ap.add_argument("--from-scan", nargs="?", const="auto", default=None,
                    help="Lấy URL từ reports/web_scan.json (mặc định path đó)")
    ap.add_argument("--from-gsc", action="store_true",
                    help="Top pages theo impressions từ fact_search_daily")
    ap.add_argument("--top", type=int, default=20, help="Số trang khi --from-gsc")
    ap.add_argument("--strategy", choices=["mobile", "desktop", "both"],
                    default="mobile", help="Mặc định mobile (mobile-first indexing)")
    ap.add_argument("--key-env", default="PSI_API_KEY", help="Env var chứa API key")
    ap.add_argument("--out", default=str(WS_ROOT / "reports"), help="Thư mục output")
    ap.add_argument("--limit", type=int, default=50, help="Giới hạn số URL tối đa")
    args = ap.parse_args()

    key = os.environ.get(args.key_env, "")
    if not key:
        print(f"[!] Thiếu env {args.key_env} - xem 00_HARNESS_CORE/API_SETUP_GUIDE.md mục 4")
        return 2

    urls = collect_urls(args)[: args.limit]
    if not urls:
        print("[!] Không có URL nào. Dùng --url, --from-scan, --from-gsc hoặc --file.")
        return 2

    strategies = ["mobile", "desktop"] if args.strategy == "both" else [args.strategy]
    results = []
    for i, url in enumerate(urls):
        for strat in strategies:
            print(f"[{i + 1}/{len(urls)}] {strat}: {url}", flush=True)
            r = run_psi(url, strat, key)
            if not r["ok"]:
                results.append({"url": url, "strategy": strat, "ok": False,
                                "error": r["error"]})
                if "429" in r["error"]:
                    print("    [!] Quota 429 - dừng sớm, chạy lại sau khi reset")
                    break
            else:
                results.append({"url": url, "strategy": strat, "ok": True,
                                **extract(r["data"])})
            time.sleep(SLEEP_BETWEEN)

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "api": "pagespeedonline/v5",
        "note": "Lab data = Lighthouse snapshot; field data = CrUX (sắp tách sang CrUX API). "
                "Chỉ field data phản ánh CWV thật của user.",
        "thresholds": THRESHOLDS,
        "results": results,
    }
    (outdir / "cwv.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # markdown report
    lines = ["# Core Web Vitals Report", "",
             f"- Generated: {payload['generated_at']}",
             f"- URLs: {len(urls)} x strategies {strategies}",
             "- Nguồn: PageSpeed Insights API (Lighthouse lab + CrUX field nếu có)",
             "- Ngưỡng good: LCP<=2.5s, INP<=200ms, CLS<=0.1", "",
             "| URL | Strategy | Perf | LCP | INP | CLS | Field LCP | Field INP | Field CLS |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        if not r.get("ok"):
            lines.append(f"| {r['url']} | {r['strategy']} | ERROR | {r['error'][:60]} | | | | | |")
            continue
        lab, field = r["lab"], r["field"]

        def fmt(m):
            v = (lab.get(m) or {}).get("display") or (lab.get(m) or {}).get("value")
            return str(v) if v is not None else "-"

        def ffield(key):
            f = field.get(key) or {}
            v = f.get("value")
            if v is None:
                return "-"
            if key == "cumulative-layout-shift":
                return f"{v:.2f} ({f.get('category', '?')})"
            return f"{v}ms ({f.get('category', '?')})"

        lines.append(
            f"| {r['url']} | {r['strategy']} | {r['scores']['performance']} | "
            f"{fmt('lcp')} ({lab['lcp']['verdict']}) | {fmt('inp')} ({lab['inp']['verdict']}) | "
            f"{fmt('cls')} ({lab['cls']['verdict']}) | {ffield('largest-contentful-paint')} | "
            f"{ffield('interaction-to-next-paint')} | {ffield('cumulative-layout-shift')} |")
    lines += ["", "## Lưu ý", "",
              "- INP lab có thể thiếu trên trang ít tương tác - Lighthouse fallback TBT.",
              "- Field data trống = trang chưa đủ traffic cho CrUX hoặc API đã tách CrUX.",
              "- Verdict dựa trên lab; ưu tiên field data khi có.", ""]
    (outdir / "cwv.md").write_text("\n".join(lines), encoding="utf-8")

    ok = sum(1 for r in results if r.get("ok"))
    print(f"[+] Xong: {ok}/{len(results)} checks -> {outdir}/cwv.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
