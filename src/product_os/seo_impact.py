"""SEO Impact read-model - dịch dữ liệu SEO thô sang business outcome.

Nguyên tắc (áp dụng cho mọi output):
- Mọi chỉ số kèm baseline so sánh (kỳ trước / đối thủ / vị trí kỳ vọng).
- est_revenue_vnd trong v_keyword_business_impact là phân bổ tỷ lệ tuyến tính
  clicks -> revenue, KHÔNG phải attribution thật. Chỉ dùng xếp hạng tương đối.
- Mọi metric trả về đều có entry trong METRIC_GLOSSARY để UI/report dịch sang
  ngôn ngữ business cho người không chuyên SEO.
"""

from __future__ import annotations

import sqlite3
from typing import Any

# Dịch chỉ số SEO -> ngôn ngữ business. UI và skill seo-impact-review dùng chung.
METRIC_GLOSSARY: dict[str, dict[str, str]] = {
    "clicks": {
        "name": "Clicks (lượt click từ Google)",
        "meaning": "Số lần người dùng bấm vào site từ kết quả tìm kiếm trong kỳ.",
        "so_what": "Clicks xấp xỉ lượt truy cập organic thực tế - đây là cửa ngõ của funnel New User.",
        "action": "Clicks tăng nhưng conversion thấp -> vấn đề ở trang đích/CRO, không phải SEO.",
    },
    "impressions": {
        "name": "Impressions (lượt hiển thị)",
        "meaning": "Số lần site xuất hiện trong kết quả tìm kiếm, kể cả khi không được click.",
        "so_what": "Impressions cao + clicks thấp = đang hiện nhưng không đủ hấp dẫn/đủ cao để được click.",
        "action": "Tách riêng: impressions đo 'độ phủ', clicks đo 'độ hấp dẫn' - tối ưu từng cái khác nhau.",
    },
    "avg_position": {
        "name": "Vị trí trung bình",
        "meaning": "Thứ hạng trung bình của site trên SERP, weighted theo impressions.",
        "so_what": "Hạng 4-20 là 'vùng vàng': đủ gần top để cải thiện, chưa đủ gần để tự nhiên đạt traffic lớn.",
        "action": "Hạng 4-20 + impressions cao -> ưu tiên on-page/title trước mọi việc khác (striking distance).",
    },
    "ctr": {
        "name": "CTR (tỷ lệ click/hiển thị)",
        "meaning": "% lượt hiển thị chuyển thành click. Kỳ vọng theo vị trí: top1 ~28%, top3 ~11%, top10 ~2.2%.",
        "so_what": "CTR thấp hơn chuẩn vị trí = title/meta không hấp dẫn hoặc sai intent.",
        "action": "A/B title/meta description trước khi đổ tiền viết content mới.",
    },
    "est_revenue_vnd": {
        "name": "Revenue ước lượng (phân bổ tỷ lệ)",
        "meaning": "Clicks của keyword / tổng clicks x tổng revenue funnel 28 ngày. ƯỚC LƯỢNG, không phải doanh thu thật.",
        "so_what": "Dùng để xếp hạng keyword nào đáng ưu tiên trước - keyword traffic lớn + conversion tốt của site = giá trị cao.",
        "action": "Chỉ so sánh tương đối giữa các keyword. Cấm kết luận 'keyword X tạo ra Y đồng'.",
    },
    "traffic_share_pct": {
        "name": "Tỷ trọng traffic organic",
        "meaning": "% clicks của keyword này trên tổng clicks organic 28 ngày.",
        "so_what": "Tập trung cao = rủi ro cannibalization và phụ thuộc; phân tán đều = portfolio khỏe.",
        "action": "Keyword >20% share cần theo dõi sát - tụt hạng 1 keyword = mất lớn.",
    },
    "referring_domains": {
        "name": "Referring domains (domain trỏ link về)",
        "meaning": "Số domain KHÁC NHAU có chứa link trỏ về site. 10 link từ 1 domain chỉ tính 1.",
        "so_what": "Google đánh giá link theo số domain độc lập, không theo số link - 100 link cùng 1 báo = gần như vô giá trị.",
        "action": "Mục tiêu tăng số domain mới/tháng, không phải tổng link. Link từ domain lạ quan trọng hơn link thứ 50 từ báo lớn.",
    },
    "dofollow_pct": {
        "name": "% link dofollow",
        "meaning": "Tỷ lệ link truyền 'link equity' cho site (nofollow/ugc/sponsored không truyền hoặc truyền ít).",
        "so_what": "Profile toàn nofollow = site không nhận được tín hiệu ranking từ backlink.",
        "action": "Dofollow <30% cần xem lại chiến lược outreach - ưu tiên link editorial tự nhiên.",
    },
    "new_links": {
        "name": "Link mới (so với snapshot trước)",
        "meaning": "Backlink xuất hiện trong snapshot mới nhất mà chưa có ở snapshot trước.",
        "so_what": "Link velocity tăng đều = tín hiệu tăng trưởng tự nhiên; đột biến = có thể là campaign trả phí (cần kiểm chứng).",
        "action": "Link mới từ domain mới -> kiểm tra chất lượng (niche liên quan? traffic thật?); link mới hàng loạt cùng anchor -> rủi ro spam signal.",
    },
    "keyword_difficulty": {
        "name": "Keyword Difficulty (độ khó từ khóa)",
        "meaning": "Điểm 0-100 ước lượng mức độ cạnh tranh của keyword trên SERP (thang riêng từng provider).",
        "so_what": "Cao = đối thủ mạnh, cần nhiều link/content để thắng; thấp = cơ hội nhanh.",
        "action": "Ưu tiên keyword volume cao + difficulty thấp + intent transactional. KHÔNG so sánh chéo giữa 2 provider khác nhau.",
    },
    "monthly_volume": {
        "name": "Search volume (lượt tìm/tháng)",
        "meaning": "Ước lượng số lượt tìm kiếm trung bình mỗi tháng của keyword trên thị trường.",
        "so_what": "Volume là trần nhu cầu; rank top1 chỉ lấy được ~28-30% volume thành clicks.",
        "action": "Nhân volume x CTR kỳ vọng theo vị trí mục tiêu để ước clicks tiềm năng trước khi đầu tư.",
    },
    "competitor_share": {
        "name": "Tỷ trọng SERP của đối thủ",
        "meaning": "% keyword trong nhóm mục tiêu mà domain đối thủ xuất hiện top 10.",
        "so_what": "Đối thủ chiếm share cao ở keyword mình chưa có mặt = content gap cụ thể, biết chính xác phải viết gì.",
        "action": "Lập danh sách keyword 'đối thủ có - mình không' -> ưu tiên theo volume x intent.",
    },
}


def _q(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    try:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    except sqlite3.Error:
        return []


def _q1(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> dict[str, Any] | None:
    rows = _q(conn, sql, params)
    return rows[0] if rows else None


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name=?",
        (name,)).fetchone() is not None


def keyword_impact(conn: sqlite3.Connection, limit: int = 50) -> dict[str, Any]:
    """Top keyword theo est_revenue_vnd từ v_keyword_business_impact."""
    if not _table_exists(conn, "v_keyword_business_impact"):
        return {"keywords": [], "note": "Chưa có fact_search_daily hoặc view chưa tạo."}
    rows = _q(conn, """
        SELECT keyword, clicks, imps, avg_pos, landing_page,
               traffic_share_pct, est_revenue_vnd, opportunity_bucket
        FROM v_keyword_business_impact
        ORDER BY est_revenue_vnd DESC NULLS LAST
        LIMIT ?""", (limit,))
    for r in rows:
        r["bucket_label"] = {
            "top3": "Đang top 3 - giữ vững, mở rộng intent phụ",
            "striking_distance": "Hạng 4-20 - quick win on-page/title",
            "other": "Ngoài vùng ưu tiên - chỉ xử lý khi có demand proof",
        }.get(r.get("opportunity_bucket"), "")
    return {"keywords": rows, "window_days": 28,
            "note": "est_revenue_vnd = phân bổ tỷ lệ clicks->revenue, chỉ so sánh tương đối."}


def backlink_profile(conn: sqlite3.Connection) -> dict[str, Any]:
    """Profile backlink theo target_domain + new/lost links giữa 2 snapshot."""
    out: dict[str, Any] = {"profiles": [], "new_links": [], "lost_links": [],
                           "top_anchors": [], "top_sources": [], "snapshots": []}
    if not _table_exists(conn, "fact_backlink_snapshot"):
        return {**out, "note": "Chưa có backlink data - ingest qua product-os ingest backlinks-csv."}

    snaps = _q(conn, "SELECT DISTINCT snapshot_date FROM fact_backlink_snapshot ORDER BY snapshot_date DESC LIMIT 5")
    out["snapshots"] = [s["snapshot_date"] for s in snaps]
    if not snaps:
        return out

    latest = snaps[0]["snapshot_date"]
    if _table_exists(conn, "v_backlink_profile"):
        out["profiles"] = _q(conn, """
            SELECT target_domain, referring_domains, total_links, dofollow_pct, snapshot_date
            FROM v_backlink_profile ORDER BY referring_domains DESC LIMIT 20""")

    out["top_anchors"] = _q(conn, """
        SELECT anchor_text, COUNT(*) links, COUNT(DISTINCT source_domain) domains
        FROM fact_backlink_snapshot
        WHERE snapshot_date = ? AND anchor_text != ''
        GROUP BY anchor_text ORDER BY domains DESC, links DESC LIMIT 15""", (latest,))

    out["top_sources"] = _q(conn, """
        SELECT source_domain, COUNT(*) links, COUNT(DISTINCT target_domain) targets
        FROM fact_backlink_snapshot
        WHERE snapshot_date = ?
        GROUP BY source_domain ORDER BY links DESC LIMIT 15""", (latest,))

    if len(snaps) >= 2:
        prev = snaps[1]["snapshot_date"]
        out["new_links"] = _q(conn, """
            SELECT source_domain, source_url, target_url, anchor_text, link_type
            FROM fact_backlink_snapshot
            WHERE snapshot_date = ?
              AND (source_url, target_url) NOT IN (
                  SELECT source_url, target_url FROM fact_backlink_snapshot
                  WHERE snapshot_date = ?)
            ORDER BY source_domain LIMIT 100""", (latest, prev))
        out["lost_links"] = _q(conn, """
            SELECT source_domain, source_url, target_url, anchor_text
            FROM fact_backlink_snapshot
            WHERE snapshot_date = ?
              AND (source_url, target_url) NOT IN (
                  SELECT source_url, target_url FROM fact_backlink_snapshot
                  WHERE snapshot_date = ?)
            ORDER BY source_domain LIMIT 100""", (prev, latest))

    return out


def keyword_market(conn: sqlite3.Connection, limit: int = 50) -> dict[str, Any]:
    """Keyword demand snapshot mới nhất join GSC impact -> opportunity list."""
    out: dict[str, Any] = {"keywords": [], "snapshot_date": None}
    if not _table_exists(conn, "fact_keyword_snapshot"):
        return {**out, "note": "Chưa có keyword demand data - ingest keywords-csv."}
    latest = _q1(conn, "SELECT MAX(snapshot_date) d FROM fact_keyword_snapshot")
    if not latest or not latest.get("d"):
        return out
    out["snapshot_date"] = latest["d"]
    out["keywords"] = _q(conn, """
        SELECT k.keyword, k.monthly_volume, k.keyword_difficulty, k.cpc, k.our_position,
               g.clicks, g.imps, g.avg_pos, g.est_revenue_vnd, g.opportunity_bucket
        FROM fact_keyword_snapshot k
        LEFT JOIN v_keyword_business_impact g ON lower(g.keyword) = lower(k.keyword)
        WHERE k.snapshot_date = ?
        ORDER BY COALESCE(k.monthly_volume, 0) DESC
        LIMIT ?""", (latest["d"], limit))
    return out


def serp_competitors(conn: sqlite3.Connection, limit: int = 30) -> dict[str, Any]:
    """Đối thủ chiếm top 10 nhiều keyword nhất + keyword mình vắng mặt."""
    out: dict[str, Any] = {"competitors": [], "gap_keywords": [], "snapshot_date": None}
    if not _table_exists(conn, "fact_serp_snapshot"):
        return {**out, "note": "Chưa có SERP data - ingest serp-csv."}
    latest = _q1(conn, "SELECT MAX(snapshot_date) d FROM fact_serp_snapshot")
    if not latest or not latest.get("d"):
        return out
    snap = latest["d"]
    out["snapshot_date"] = snap

    out["competitors"] = _q(conn, """
        SELECT domain,
               COUNT(DISTINCT keyword) keywords_present,
               COUNT(*) top10_slots,
               ROUND(AVG(CASE WHEN position <= 3 THEN 1.0 ELSE 0 END) * 100, 1) top3_pct
        FROM fact_serp_snapshot
        WHERE snapshot_date = ? AND position <= 10
        GROUP BY domain ORDER BY top10_slots DESC LIMIT ?""", (snap, limit))

    # Keyword có >=3 domain khác nhau tranh top10 = cạnh tranh cao, ưu tiên kiểm tra
    # xem domain mình có mặt không (đối chiếu fact_search_daily clicks > 0).
    out["gap_keywords"] = _q(conn, """
        SELECT s.keyword, COUNT(DISTINCT s.domain) competitor_domains,
               MIN(s.position) best_position,
               COALESCE(g.clicks, 0) our_clicks_28d
        FROM fact_serp_snapshot s
        LEFT JOIN (
            SELECT keyword, SUM(clicks) clicks FROM fact_search_daily
            WHERE date >= date((SELECT MAX(date) FROM fact_search_daily), '-28 days')
            GROUP BY keyword
        ) g ON lower(g.keyword) = lower(s.keyword)
        WHERE s.snapshot_date = ? AND s.position <= 10
        GROUP BY s.keyword
        HAVING competitor_domains >= 3
        ORDER BY competitor_domains DESC, COALESCE(g.clicks, 0) ASC
        LIMIT ?""", (snap, limit))
    out["gap_keywords_note"] = ("Keyword nhiều đối thủ top10. our_clicks_28d=0 nghĩa là "
                                "có demand nhưng site chưa lấy được traffic - content gap.")
    return out


def get_seo_impact(conn: sqlite3.Connection) -> dict[str, Any]:
    """Tổng hợp toàn bộ cho UI/API /api/seo-impact."""
    return {
        "glossary": METRIC_GLOSSARY,
        "keywords": keyword_impact(conn),
        "gsc_growth": _gsc_growth(conn),
        "backlinks": backlink_profile(conn),
        "keyword_market": keyword_market(conn),
        "serp": serp_competitors(conn),
    }


def _gsc_growth(conn: sqlite3.Connection) -> dict[str, Any]:
    if not _table_exists(conn, "fact_search_daily"):
        return {}
    try:
        from . import gsc_growth
        return {
            "striking_distance": gsc_growth.find_striking_distance(conn, days=28, limit=15),
            "cannibalization": gsc_growth.find_seo_cannibalization(conn, days=28, limit=15),
            "content_decay": gsc_growth.find_content_decay(conn, window_days=28, limit=15),
        }
    except Exception:
        return {}
