#!/usr/bin/env python3
"""
SEO IMPACT REPORT - dịch dữ liệu SEO thô sang business outcome (pack seo-intelligence).

Đọc Data Mart, tổng hợp qua product_os.seo_impact rồi in báo cáo Markdown:
keyword impact (est. revenue tương đối), striking distance, backlink profile
(new/lost links), keyword demand thị trường, SERP đối thủ - mỗi mục kèm
glossary dịch sang ngôn ngữ business.

QUY TẮC: est_revenue_vnd là phân bổ tỷ lệ tuyến tính, chỉ so sánh tương đối.

Usage:
    ./.venv/bin/python scripts/seo_impact_report.py [--limit 20] [--json]
"""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
DB_PATH = WS_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"


def main() -> int:
    p = argparse.ArgumentParser(description="Báo cáo SEO impact gắn business outcome")
    p.add_argument("--limit", type=int, default=15)
    p.add_argument("--json", action="store_true", help="Xuất JSON thay vì Markdown")
    args = p.parse_args()

    if not DB_PATH.exists():
        print("[!] Chưa có Data Mart. Chạy product-os setup trước.")
        return 1
    try:
        from product_os import seo_impact
    except ImportError:
        print("[!] Không import được product_os.seo_impact - kiểm tra cài đặt package.")
        return 1

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        mode = conn.execute(
            "SELECT value FROM meta WHERE key='dataset_mode'").fetchone()
        mode = mode[0] if mode else "unknown"
        data = seo_impact.get_seo_impact(conn)
    finally:
        conn.close()

    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
        return 0

    print("# SEO Impact Report")
    print(f"\n> dataset_mode: `{mode}`"
          + ("  ⚠️ SAMPLE DATA - cấm kết luận kinh doanh" if mode == "sample" else ""))
    print("> est_revenue_vnd = phân bổ tỷ lệ clicks->revenue, CHỈ so sánh tương đối.\n")

    kws = (data.get("keywords") or {}).get("keywords") or []
    print(f"## 1. Keyword tạo business impact (top {min(args.limit, len(kws))})")
    if kws:
        print("| Keyword | Clicks 28d | Vị trí | Rev. ước lượng* | Nhóm |")
        print("|---|---|---|---|---|")
        for k in kws[:args.limit]:
            print(f"| {k['keyword']} | {k['clicks']} | {k['avg_pos']} | "
                  f"{k['est_revenue_vnd']:,.0f} | {k.get('bucket_label','')} |")
    else:
        print("_Chưa có dữ liệu GSC._")

    sd = ((data.get("gsc_growth") or {}).get("striking_distance") or {}).get("keywords") or []
    print(f"\n## 2. Striking distance - quick win ({len(sd)} keyword)")
    for k in sd[:args.limit]:
        print(f"- `{k['keyword']}` - hạng {k['avg_position']}, +{k['potential_clicks_lift']} clicks tiềm năng")
    if not sd:
        print("_Không có._")

    bl = data.get("backlinks") or {}
    prof = bl.get("profiles") or []
    print(f"\n## 3. Backlink profile ({len(bl.get('snapshots') or [])} snapshots)")
    if prof:
        print("| Domain | Referring domains | Links | Dofollow % |")
        print("|---|---|---|---|")
        for r in prof[:args.limit]:
            print(f"| {r['target_domain']} | {r['referring_domains']} | {r['total_links']} | {r['dofollow_pct']}% |")
        print(f"\nLink mới: {len(bl.get('new_links') or [])} | Link mất: {len(bl.get('lost_links') or [])}")
    else:
        print(f"_{bl.get('note', 'Chưa có backlink data - ingest backlinks-csv.')}_")

    km = (data.get("keyword_market") or {}).get("keywords") or []
    print(f"\n## 4. Keyword thị trường (snapshot {(data.get('keyword_market') or {}).get('snapshot_date') or '-'})")
    if km:
        print("| Keyword | Volume | Độ khó | Vị trí | Rev.* |")
        print("|---|---|---|---|---|")
        for k in km[:args.limit]:
            rev = k.get("est_revenue_vnd")
            print(f"| {k['keyword']} | {k['monthly_volume']} | {k['keyword_difficulty']} | "
                  f"{k.get('our_position') or '-'} | {rev:,.0f}* |" if rev is not None else
                  f"| {k['keyword']} | {k['monthly_volume']} | {k['keyword_difficulty']} | "
                  f"{k.get('our_position') or '-'} | - |")
    else:
        print("_Chưa có keyword demand data - ingest keywords-csv._")

    sp = data.get("serp") or {}
    comps = sp.get("competitors") or []
    print(f"\n## 5. Đối thủ SERP (snapshot {sp.get('snapshot_date') or '-'})")
    if comps:
        print("| Domain | Keywords top10 | Top10 slots | % Top3 |")
        print("|---|---|---|---|")
        for c in comps[:args.limit]:
            print(f"| {c['domain']} | {c['keywords_present']} | {c['top10_slots']} | {c['top3_pct']}% |")
    else:
        print(f"_{sp.get('note', 'Chưa có SERP data - ingest serp-csv.')}_")

    print("\n---")
    print("Glossary đầy đủ (metric -> ý nghĩa business) xem trong UI tab SEO Impact "
          "hoặc `seo_impact.METRIC_GLOSSARY`.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
