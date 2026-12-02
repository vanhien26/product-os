#!/usr/bin/env python3
"""Turn a bounded web scan and optional GSC data into an evidence-led review."""

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
ROOT = WS_ROOT
DB_PATH = ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"


def gsc_by_page(db_path=DB_PATH):
    if not db_path.is_file():
        return {}, "Chưa có data mart"
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        meta = dict(conn.execute("SELECT key, value FROM meta"))
        if meta.get("dataset_mode") != "real" or meta.get("gsc_dataset_mode") != "real":
            return {}, "GSC chưa được xác nhận là dữ liệu thật"
        rows = conn.execute("""SELECT page, SUM(clicks) clicks, SUM(impressions) impressions,
                                     MIN(date) start_date, MAX(date) end_date
                              FROM fact_search_daily WHERE page != '' GROUP BY page""").fetchall()
        return {row[0]: {"clicks": row[1], "impressions": row[2],
                         "start": row[3], "end": row[4]} for row in rows}, None
    except sqlite3.Error:
        return {}, "Không đọc được dữ liệu GSC theo URL"
    finally:
        conn.close()


def citations_by_page(db_path=DB_PATH):
    if not db_path.is_file():
        return {}, "Chưa có data mart"
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        meta = dict(conn.execute("SELECT key, value FROM meta"))
        sources = [source for source in ("bing_ai_performance", "clarity_ai_visibility")
                   if meta.get(f"{source}_dataset_mode") == "real"]
        if not sources:
            return {}, "Chưa nạp AI citation đã xác nhận"
        result = {}
        for source in sources:
            latest = conn.execute("SELECT MAX(period_end) FROM fact_ai_citations "
                                  "WHERE source=? AND report_view='page'", (source,)).fetchone()[0]
            if latest:
                rows = conn.execute("SELECT page, period_start, period_end, citations "
                                    "FROM fact_ai_citations WHERE source=? AND report_view='page' "
                                    "AND period_end=?", (source, latest)).fetchall()
                for page, start, end, count in rows:
                    result.setdefault(page, []).append({"source": source, "start": start,
                                                         "end": end, "citations": count})
        return result, None if result else "Chưa có citation view theo trang"
    except sqlite3.Error:
        return {}, "Chưa có bảng AI citation hoặc không đọc được dữ liệu"
    finally:
        conn.close()


def build_review(scan, gsc=None, gsc_gap=None, citations=None, citation_gap=None):
    gsc = gsc or {}
    citations = citations or {}
    pages = scan.get("pages", [])
    issues = scan.get("issues", [])
    affected = defaultdict(list)
    for finding in issues:
        affected[finding["code"]].append(finding)
    lines = ["# Review website sau onboarding", "",
             f"- Website: {scan['website_url']}",
             f"- Scan lúc: {scan['scanned_at']}",
             f"- Độ phủ: {scan['pages_scanned']}/{scan['max_pages']} trang trong giới hạn; "
             f"{scan.get('remaining_urls', 0)} URL còn chờ; "
             f"{scan.get('sitemap_urls_seen', 0)} URL thấy trong sitemap.",
             "- Phạm vi: HTML/HTTP công khai. Kết luận nội dung, E-E-A-T và CRO cần review bổ sung.",
             "", "## What: Phát hiện kỹ thuật", ""]
    if not issues:
        lines.append("Không thấy vấn đề trong mẫu đã quét. Đây không phải xác nhận toàn website không có lỗi.")
    for code, findings in sorted(affected.items(), key=lambda item: (item[1][0]["severity"] != "high", -len(item[1]))):
        sample = findings[0]
        lines.append(f"- **{code}: {len(findings)} URL trong mẫu scan.** {sample['evidence']} "
                     f"Ví dụ: {sample['url']}. Hướng sửa: {sample['suggested_fix']}")
    lines += ["", "## So What: Trang và nhóm nội dung cần xem", ""]
    if gsc_gap:
        lines.append(f"- GSC: {gsc_gap}. Chưa thể dùng traffic tìm kiếm để xếp thứ tự sửa.")
    else:
        matched = [(page["url"], gsc[page["url"]]) for page in pages if page["url"] in gsc]
        if matched:
            for url, metric in sorted(matched, key=lambda pair: pair[1]["clicks"], reverse=True)[:5]:
                lines.append(f"- {url}: {metric['clicks']} clicks / {metric['impressions']} impressions "
                             f"trong kỳ {metric['start']} đến {metric['end']} (GSC, chỉ các URL khớp chính xác).")
        else:
            lines.append("- GSC không có dòng page khớp chính xác URL đã quét. Chưa suy ra trang không có nhu cầu tìm kiếm.")
    groups = Counter((urlsplit(page["url"]).path.strip("/").split("/")[0] or "home")
                     for page in pages if page.get("status") == 200)
    if groups:
        lines.append("- Nhóm URL trong mẫu: " + ", ".join(f"{name} ({count})" for name, count in groups.most_common(8))
                     + ". Đây là nhóm theo đường dẫn, chưa phải topic cluster được xác nhận.")
    if citation_gap:
        lines.append(f"- AI citation: {citation_gap}. Citation và AI referral là hai phép đo khác nhau.")
    else:
        cited_pages = [(page["url"], citations[page["url"]]) for page in pages
                       if page["url"] in citations]
        if cited_pages:
            for url, observations in cited_pages[:5]:
                for observation in observations:
                    lines.append(f"- {url}: {observation['citations']} citations theo "
                                 f"{observation['source']} trong kỳ {observation['start']} đến "
                                 f"{observation['end']}. Không cộng với nguồn hoặc kỳ khác.")
        else:
            lines.append("- Không thấy URL scan trong citation page view đã nạp; chưa suy ra trang không được AI trích dẫn.")
    lines += ["", "## Now What: Review và sửa theo từng luồng", "",
              "1. **Technical audit và revamp:** Sửa lỗi HTTP và link trên URL quan trọng, kiểm tra lại robots, noindex, canonical, duplicate title. Trước khi sửa nhiều trang, xác định lỗi đến từ template, CMS hay từng bài.",
              "2. **Content và topical authority:** Với từng nhóm URL, đối chiếu query GSC, intent và nội dung thực tế. Chọn trang trụ cột, trang hỗ trợ và liên kết nội bộ dựa trên câu hỏi người dùng; không suy ra topic gap chỉ từ đường dẫn.",
              "3. **E-E-A-T:** Review tác giả, nguồn, ngày cập nhật, độ chính xác của claim và cách nội dung được tạo. Với chủ đề sức khỏe, tài chính hoặc an toàn, cần người có chuyên môn xác nhận.",
              "4. **Web tactics và CRO:** Kiểm tra bước tiếp theo trên trang, CTA, biểu mẫu và event tương ứng trong GA4. Data mart hiện không map GA4 landing URL với feature, nên chưa thể kết luận tác động chuyển đổi từ scan này.",
              "5. **Đối soát:** Scan lại URL sau khi sửa, theo dõi GSC/GA4 cùng kỳ so sánh và ghi kết quả vào decision log.",
              "", "## Quy tắc quyết định", "",
              "Chọn tối đa ba việc đầu tiên khi đã có bằng chứng về trang bị ảnh hưởng, nhu cầu người dùng và khả năng sửa. "
              "Nếu thiếu GSC/GA4, ghi đây là thứ tự kiểm tra kỹ thuật, không phải dự báo tăng trưởng. "
              "Xem `packs/web-analytics/seo_geo_review.md` để review chi tiết.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Tạo review kỹ thuật và cơ hội từ báo cáo scan")
    parser.add_argument("--scan", type=Path, default=ROOT / "reports" / "web_scan.json")
    parser.add_argument("--out", type=Path, default=ROOT / "reports" / "web_review.md")
    args = parser.parse_args()
    scan = json.loads(args.scan.read_text(encoding="utf-8"))
    gsc, gap = gsc_by_page()
    citations, citation_gap = citations_by_page()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(build_review(scan, gsc, gap, citations, citation_gap), encoding="utf-8")
    print(f"[+] Đã tạo {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
