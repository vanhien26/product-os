#!/usr/bin/env python3
"""loop.py - Chạy một chu kỳ OPERATING_LOOP pha 3 (Loop).

Bản chất Loop: dữ liệu chảy vào -> decision log tích lũy -> đối soát ->
tín hiệu xấu quay lại Scan & Action. Script này đóng gói chu kỳ đó thành
1 lệnh, dùng cho cron/launchd hàng ngày-tuần.

Các bước (chọn bằng flag):
  --ingest      ingest GA4 + GSC theo env credentials (bỏ qua nguồn thiếu env)
  --inspect N   GSC URL Inspection cho top N pages (quota ~2000/ngày - nên weekly)
  --audit       track_decisions.py --audit (đối soát decision đến hạn)
  --knowledge   check_knowledge_freshness.py
  --cwv         check_cwv.py --from-gsc (cần PSI_API_KEY; nên monthly)
  --dashboard   build_dashboard.py
  --all         tất cả bước trên (inspect=50, cwv tắt vì tốn quota)

Sau các bước, script đánh giá TÍN HIỆU và in danh sách quay lại
Scan & Action nếu có. Exit code luôn 0 - tín hiệu là output, không phải
lỗi crash. Dùng --strict để exit 1 khi có tín hiệu WARN.

Ví dụ cron hàng ngày:
  0 8 * * * cd /path/project-os && ./.venv/bin/python scripts/loop.py --ingest --audit --dashboard >> loop.log 2>&1
"""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
DB = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
PY = str(REPO_ROOT / ".venv" / "bin" / "python")
if not Path(PY).exists():
    PY = sys.executable


def run(script: str, args: list, label: str) -> bool:
    print(f"\n{'=' * 60}\n[LOOP] {label}\n{'=' * 60}")
    cmd = [PY, str(REPO_ROOT / script)] + args
    r = subprocess.run(cmd, cwd=REPO_ROOT)
    ok = r.returncode == 0
    print(f"[LOOP] {label}: {'OK' if ok else f'FAIL (exit {r.returncode})'}")
    return ok


def env_set(*names: str) -> bool:
    return all(os.environ.get(n) for n in names)


def q1(conn, sql, params=()):
    try:
        row = conn.execute(sql, params).fetchone()
        return row[0] if row else None
    except sqlite3.Error:
        return None


def evaluate_signals() -> list:
    """Đọc state hiện tại -> danh sách tín hiệu cần quay lại Scan & Action."""
    signals = []
    if not DB.exists():
        return ["DB chưa tồn tại - quay lại Establishment (setup.sh)"]
    conn = sqlite3.connect(str(DB))
    conn.row_factory = sqlite3.Row

    # 1. Dataset health
    mode = q1(conn, "SELECT value FROM meta WHERE key='dataset_mode'") or "empty"
    last_ingest = q1(conn, "SELECT value FROM meta WHERE key='last_ingest_at'")
    if mode == "sample":
        signals.append("dataset_mode=sample - CẤM kết luận, nạp data thật (Establishment)")
    elif mode == "empty":
        signals.append("Chưa có dữ liệu - chạy ingest (Establishment)")
    elif last_ingest:
        try:
            ts = datetime.fromisoformat(str(last_ingest).replace("Z", "+00:00"))
            age = (datetime.now(ts.tzinfo) - ts).days if ts.tzinfo else \
                (datetime.now() - ts.replace(tzinfo=None)).days
            if age > 7:
                signals.append(f"Data stale {age} ngày (last_ingest={last_ingest}) - kiểm tra ingest")
        except ValueError:
            pass

    # 2. Decisions: quá hạn / missed / no_data
    overdue = q1(conn, """SELECT COUNT(*) FROM decision_audit_trail
        WHERE status='IN_PROGRESS' AND review_date < date('now')""") or 0
    missed = q1(conn, """SELECT COUNT(*) FROM decision_audit_trail
        WHERE status IN ('MISSED','NO_DATA')""") or 0
    in_prog = q1(conn, """SELECT COUNT(*) FROM decision_audit_trail
        WHERE status='IN_PROGRESS'""") or 0
    if overdue:
        signals.append(f"{overdue} decision QUÁ HẠN review chưa đối soát - chạy decide --audit / xem lại")
    if missed:
        signals.append(f"{missed} decision MISSED/NO_DATA - review giả thuyết, ghi bài học")
    if in_prog == 0:
        signals.append("Chưa có decision IN_PROGRESS nào - Loop không tạo giá trị nếu không log quyết định")

    # 3. Index coverage: URL không PASS
    try:
        bad_idx = q1(conn, """SELECT COUNT(*) FROM fact_index_daily
            WHERE date=(SELECT MAX(date) FROM fact_index_daily)
            AND verdict IS NOT NULL AND verdict NOT IN ('PASS','NEUTRAL')""") or 0
        if bad_idx:
            signals.append(f"{bad_idx} URL verdict != PASS trong lần inspect gần nhất - xem coverage_state")
    except sqlite3.Error:
        pass

    # 4. CWV regression từ report mới nhất
    cwv_path = REPO_ROOT / "reports" / "cwv.json"
    if cwv_path.exists():
        try:
            data = json.loads(cwv_path.read_text(encoding="utf-8"))
            poor = []
            for r in data.get("results", []):
                if not r.get("ok"):
                    continue
                lab = r.get("lab") or {}
                for m in ("lcp", "inp", "cls"):
                    if (lab.get(m) or {}).get("verdict") == "poor":
                        poor.append(f"{r['url']}:{m}")
            if poor:
                signals.append(f"CWV POOR: {', '.join(poor[:5])} - audit hiệu năng trang")
        except (ValueError, OSError):
            pass

    # 5. Knowledge freshness: stale/unknown/missing đều là tín hiệu quay lại Scan
    fresh_json = REPO_ROOT / "00_HARNESS_CORE" / "knowledge_freshness.json"
    if not fresh_json.exists():
        fresh_json = REPO_ROOT / "reports" / "knowledge_freshness.json"
    if fresh_json.exists():
        try:
            s = (json.loads(fresh_json.read_text(encoding="utf-8"))
                 .get("summary") or {})
            stale = int(s.get("stale_count", 0) or 0)
            unknown = int(s.get("unknown_count", 0) or 0)
            missing = int(s.get("missing_count", 0) or 0)
            future = int(s.get("future_count", 0) or 0)
            parts = []
            if stale:
                parts.append(f"{stale} STALE")
            if unknown:
                parts.append(f"{unknown} UNKNOWN")
            if missing:
                parts.append(f"{missing} MISSING")
            if future:
                parts.append(f"{future} FUTURE_DATE")
            if parts:
                signals.append(
                    "Knowledge freshness: " + ", ".join(parts)
                    + " - review registry và re-ingest trước khi kết luận"
                )
        except (ValueError, OSError):
            pass

    # 6. Meta Ads: kiểm tra lệch ROAS thật & target ROAS trên cửa sổ 7 ngày gần nhất
    signals.extend(evaluate_ads_signals(conn, REPO_ROOT / "packs" / "meta-ads" / "benchmarks.yaml"))

    conn.close()
    return signals


def evaluate_ads_signals(conn: sqlite3.Connection, benchmarks_path: Path) -> list[str]:
    """Phát hiện tín hiệu OVER_ATTRIBUTED_ADS và LOW_BLENDED_ROAS từ 7 ngày gần nhất."""
    signals: list[str] = []
    over_ratio = 1.5
    target_roas = None
    if benchmarks_path.is_file():
        try:
            import yaml
            bench = yaml.safe_load(benchmarks_path.read_text(encoding="utf-8")) or {}
            fin = bench.get("financial_guardrails") or {}
            over_ratio = float(fin.get("over_attribution_ratio") or 1.5)
            target_roas = fin.get("target_blended_roas")
        except Exception:
            pass

    try:
        row = conn.execute("""
            SELECT SUM(ad_spend) AS spend,
                   SUM(ads_reported_revenue) AS rep_rev,
                   SUM(backend_revenue) AS be_rev
            FROM v_ads_blended_roas
            WHERE date >= date((SELECT MAX(date) FROM fact_ads_daily), '-6 days')
        """).fetchone()
    except sqlite3.Error:
        return signals

    if not row or not row[0] or row[0] <= 0:
        return signals
    spend, rep_rev, be_rev = float(row[0]), float(row[1] or 0), float(row[2] or 0)
    if be_rev <= 0:
        return signals

    platform_roas = rep_rev / spend
    blended_roas = be_rev / spend
    if blended_roas > 0 and (platform_roas / blended_roas) > over_ratio:
        signals.append(
            f"OVER_ATTRIBUTED_ADS: Platform ROAS ({platform_roas:.2f}x) lệch >{over_ratio:.1f}x so với True Blended ROAS ({blended_roas:.2f}x) trong 7 ngày qua"
        )
    if target_roas is not None and blended_roas < float(target_roas):
        signals.append(
            f"LOW_BLENDED_ROAS: True Blended ROAS ({blended_roas:.2f}x) thấp hơn ngưỡng mục tiêu ({float(target_roas):.2f}x)"
        )

    try:
        import sys as _s
        _src = str(Path(__file__).resolve().parents[3])
        if _src not in _s.path:
            _s.path.insert(0, _src)
        from product_os.ads_seo import analyze_paid_organic_overlap
        ov = analyze_paid_organic_overlap(conn, top_rank_threshold=3.0, limit=5)
        if ov["overlap_count"] > 0:
            kws = ", ".join(o["keyword"] for o in ov["overlaps"][:3])
            signals.append(
                f"PAID_ORGANIC_OVERLAP: {ov['overlap_count']} từ khóa Top 3 Organic vẫn đang chạy Ads ({kws}) - kiểm tra cannibalization"
            )
    except Exception:
        pass

    return signals


def send_webhook_alert(signals: list[str], webhook_url: str) -> bool:
    if not signals or not webhook_url:
        return False
    if not webhook_url.startswith(("https://", "http://")):
        print("[LOOP] Webhook URL không hợp lệ (cần http:// hoặc https://).")
        return False
    top = signals[:5]
    summary = "\n".join(f"- {s}" for s in top)
    if len(signals) > 5:
        summary += f"\n... và {len(signals) - 5} tín hiệu khác."
    text = f"[Product OS Loop] Phát hiện {len(signals)} tín hiệu cần chú ý:\n{summary}"
    payload = json.dumps({
        "text": text,
        "content": text,
        "count": len(signals),
        "signals": top,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    }, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "ProductOS-Loop/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            ok = 200 <= resp.status < 300
            print(f"[LOOP] Đã gửi webhook alert (HTTP {resp.status}).")
            return ok
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"[LOOP] Gửi webhook thất bại: {exc}")
        return False


def print_schedule_config() -> None:
    cron_daily = (
        f"0 8 * * * cd {REPO_ROOT} && {PY} scripts/loop.py "
        f"--ingest --audit --dashboard --notify-webhook >> {REPO_ROOT}/loop.log 2>&1"
    )
    cron_weekly = (
        f"30 8 * * 1 cd {REPO_ROOT} && {PY} scripts/loop.py "
        f"--inspect 50 --knowledge --dashboard --notify-webhook >> {REPO_ROOT}/loop.log 2>&1"
    )
    print("# --- Cron (Linux / macOS): chạy `crontab -e` rồi dán 2 dòng dưới ---")
    print(cron_daily)
    print(cron_weekly)
    print("\n# --- macOS launchd (lưu vào ~/Library/LaunchAgents/com.productos.loop.plist) ---")
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.productos.loop</string>
  <key>WorkingDirectory</key><string>{REPO_ROOT}</string>
  <key>ProgramArguments</key>
  <array>
    <string>{PY}</string>
    <string>scripts/loop.py</string>
    <string>--ingest</string>
    <string>--audit</string>
    <string>--dashboard</string>
    <string>--notify-webhook</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict><key>Hour</key><integer>8</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardOutPath</key><string>{REPO_ROOT}/loop.log</string>
  <key>StandardErrorPath</key><string>{REPO_ROOT}/loop.log</string>
</dict>
</plist>"""
    print(plist)


def main() -> int:
    ap = argparse.ArgumentParser(description="Chạy 1 chu kỳ Operating Loop (pha 3)")
    ap.add_argument("--ingest", action="store_true", help="Ingest GA4+GSC theo credentials")
    ap.add_argument("--inspect", type=int, nargs="?", const=50, default=None,
                    help="GSC URL Inspection top N pages (mặc định 50)")
    ap.add_argument("--audit", action="store_true", help="Đối soát decision audit trail")
    ap.add_argument("--knowledge", action="store_true", help="Knowledge freshness check")
    ap.add_argument("--cwv", action="store_true", help="CWV re-check top GSC pages")
    ap.add_argument("--dashboard", action="store_true", help="Rebuild dashboard.html")
    ap.add_argument("--all", action="store_true", help="Mọi bước (trừ cwv)")
    ap.add_argument("--strict", action="store_true", help="Exit 1 nếu có tín hiệu WARN")
    ap.add_argument("--notify-webhook", action="store_true",
                    help="Gửi cảnh báo khi có tín hiệu xấu qua URL trong env")
    ap.add_argument("--webhook-env", default="PRODUCT_OS_WEBHOOK_URL",
                    help="Tên biến môi trường chứa webhook URL (mặc định PRODUCT_OS_WEBHOOK_URL)")
    ap.add_argument("--print-schedule", action="store_true",
                    help="In cấu hình cron và macOS launchd sẵn đường dẫn repo")
    args = ap.parse_args()

    if args.print_schedule:
        print_schedule_config()
        return 0

    do_all = args.all
    steps = []

    def do_ingest():
        ok = True
        if env_set("GA4_CREDENTIALS_PATH", "GA4_PROPERTY_ID"):
            ok &= run("packs/web-analytics/ingest_ga4_api.py",
                      ["--days", "2"], "GA4 ingest")
        else:
            print("[LOOP] GA4 ingest: bỏ qua - thiếu GA4_CREDENTIALS_PATH/GA4_PROPERTY_ID")
        if env_set("GSC_CREDENTIALS_PATH", "GSC_SITE_URL"):
            ok &= run("packs/web-analytics/ingest_gsc_api.py",
                      ["--days", "7"], "GSC ingest")
        else:
            print("[LOOP] GSC ingest: bỏ qua - thiếu GSC_CREDENTIALS_PATH/GSC_SITE_URL")
        return ok

    if do_all or args.ingest:
        steps.append(("ingest", "ingest ga4+gsc", do_ingest))
    if do_all or args.inspect is not None:
        n = args.inspect or 50
        steps.append(("inspect", f"gsc-inspect top {n}",
                      lambda: run("packs/web-analytics/ingest_gsc_inspect.py",
                                  ["--from-gsc", "--top", str(n)], "Index inspection")))
    if do_all or args.audit:
        steps.append(("audit", "decision audit", lambda: run(
            "scripts/track_decisions.py", ["--audit"], "Decision đối soát")))
    if do_all or args.knowledge:
        steps.append(("knowledge", "knowledge freshness", lambda: run(
            "scripts/check_knowledge_freshness.py", [], "Knowledge freshness")))
    if do_all or args.dashboard:
        steps.append(("dashboard", "build dashboard", lambda: run(
            "scripts/build_dashboard.py", [], "Dashboard")))
    if args.cwv:
        def do_cwv():
            if not env_set("PSI_API_KEY"):
                print("[LOOP] CWV: bỏ qua - thiếu PSI_API_KEY")
                return True
            return run("scripts/check_cwv.py", ["--from-gsc", "--top", "10",
                                                "--strategy", "mobile"], "CWV check")
        steps.append(("cwv", "CWV re-check", do_cwv))

    if not steps:
        print(__doc__)
        return 2

    print(f"[LOOP] Bắt đầu chu kỳ - {datetime.now().isoformat(timespec='seconds')}")
    results = {}
    for name, label, fn in steps:
        try:
            results[name] = bool(fn())
        except Exception as e:  # không để 1 bước làm sập cả loop
            print(f"[LOOP] {label}: EXCEPTION {e}")
            results[name] = False

    signals = evaluate_signals()
    print(f"\n{'=' * 60}\n[LOOP] TÍN HIỆU - {len(signals)} mục cần chú ý\n{'=' * 60}")
    if not signals:
        print("[OK] Không có tín hiệu xấu. Loop khỏe.")
    for i, s in enumerate(signals, 1):
        print(f"  {i}. {s}")
    if signals:
        print("\n[i] Tín hiệu trên nghĩa là cần quay lại pha Scan & Action:")
        print("    scan / cwv / review-web / decide --add / ingest lại nguồn lỗi.")
        if args.notify_webhook:
            webhook_url = os.environ.get(args.webhook_env, "").strip()
            if webhook_url:
                send_webhook_alert(signals, webhook_url)
            else:
                print(f"[LOOP] Bỏ qua webhook: chưa đặt biến môi trường {args.webhook_env}.")

    print("\n[LOOP] Kết quả bước:",
          ", ".join(f"{k}={'OK' if v else 'FAIL'}" for k, v in results.items()))
    return 1 if (args.strict and signals) else 0


if __name__ == "__main__":
    sys.exit(main())
