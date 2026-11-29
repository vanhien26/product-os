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
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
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

    # 5. Knowledge freshness stale (đọc summary json nếu có)
    fresh_json = REPO_ROOT / "reports" / "knowledge_freshness.json"
    if fresh_json.exists():
        try:
            s = (json.loads(fresh_json.read_text(encoding="utf-8"))
                 .get("summary") or {})
            if s.get("stale_count"):
                signals.append(f"{s['stale_count']} knowledge source STALE - review/re-ingest")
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
    return signals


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
    args = ap.parse_args()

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

    print("\n[LOOP] Kết quả bước:",
          ", ".join(f"{k}={'OK' if v else 'FAIL'}" for k, v in results.items()))
    return 1 if (args.strict and signals) else 0


if __name__ == "__main__":
    sys.exit(main())
