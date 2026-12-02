"""GSC Growth & Refresh Engine - phân tích fact_search_daily thuần SQL.

4 năng lực:
- find_seo_cannibalization: keyword có >=2 URL cùng nhận impressions/clicks.
- find_striking_distance: keyword hạng 4-20, impressions cao nhưng CTR thấp.
- find_content_decay: URL tụt clicks/position giữa 2 kỳ 28 ngày -> Content Refresh.
- generate_content_brief: dàn ý bài viết bám câu hỏi tìm kiếm thật + insight memory.
"""

from __future__ import annotations

import sqlite3
from typing import Any

POSITION_BENCHMARK_CTR = {
    # CTR kỳ vọng thô theo vị trí trung bình (tham khảo industry avg)
    1: 28.0, 2: 15.0, 3: 11.0, 4: 8.0, 5: 6.5, 6: 5.0, 7: 4.0, 8: 3.2,
    9: 2.6, 10: 2.2, 11: 1.8, 12: 1.5, 13: 1.3, 14: 1.1, 15: 1.0,
    16: 0.9, 17: 0.8, 18: 0.75, 19: 0.7, 20: 0.65,
}


def _latest_date(conn: sqlite3.Connection) -> str | None:
    """Trả về ngày dữ liệu mới nhất (YYYY-MM-DD) trong fact_search_daily."""
    row = conn.execute("SELECT MAX(date) FROM fact_search_daily").fetchone()
    return row[0] if row and row[0] else None


def find_seo_cannibalization(
    conn: sqlite3.Connection,
    days: int = 28,
    min_impressions: int = 10,
    limit: int = 50,
) -> dict[str, Any]:
    """Keyword có từ 2 URL trở lên cùng nhận impressions/clicks trong kỳ.

    Cannibalization = nhiều trang cạnh tranh cùng 1 query -> Google phân tán
    tín hiệu, thứ hạng và CTR đều tụt. Cần gộp intent hoặc 301/canonical về 1 URL.
    """
    conn.row_factory = sqlite3.Row
    end = _latest_date(conn)
    if not end:
        return {"days": days, "min_impressions": min_impressions, "keywords_found": 0, "keywords": []}

    rows = conn.execute(
        """
        WITH kw_pages AS (
            SELECT keyword, page,
                   SUM(impressions) imps, SUM(clicks) clks,
                   ROUND(SUM(position * impressions) / NULLIF(SUM(impressions), 0), 2) avg_pos
            FROM fact_search_daily
            WHERE date >= date(?, ?)
              AND page != ''
            GROUP BY keyword, page
            HAVING SUM(impressions) >= ?
        )
        SELECT keyword, COUNT(*) AS url_count
        FROM kw_pages
        GROUP BY keyword
        HAVING COUNT(*) >= 2
        ORDER BY url_count DESC
        LIMIT ?
        """,
        (end, f"-{days} days", min_impressions, limit * 3),
    ).fetchall()

    results = []
    for r in rows[:limit]:
        detail = conn.execute(
            """
            SELECT page, imps, clks, avg_pos
            FROM (
                SELECT page,
                       SUM(impressions) imps, SUM(clicks) clks,
                       ROUND(SUM(position * impressions) / NULLIF(SUM(impressions), 0), 2) avg_pos
                FROM fact_search_daily
                WHERE date >= date(?, ?) AND keyword = ? AND page != ''
                GROUP BY page
                HAVING SUM(impressions) >= ?
            )
            ORDER BY imps DESC
            """,
            (end, f"-{days} days", r["keyword"], min_impressions),
        ).fetchall()
        results.append({
            "keyword": r["keyword"],
            "url_count": r["url_count"],
            "pages": [dict(p) for p in detail],
        })

    return {
        "days": days,
        "period_end": end,
        "min_impressions": min_impressions,
        "keywords_found": len(results),
        "keywords": results,
        "note": "Keyword có >=2 URL cùng nhận traffic. Hành động: xác định 1 URL canonical "
                "theo intent, 301/canonical phần còn lại hoặc tách keyword targeting.",
    }


def find_striking_distance(
    conn: sqlite3.Connection,
    days: int = 28,
    min_position: float = 4.0,
    max_position: float = 20.0,
    min_impressions: int = 100,
    max_ctr_pct: float | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """Keyword hạng 4-20, impressions cao nhưng CTR thấp hơn kỳ vọng vị trí.

    Đây là nhóm 'gần top' - chỉ cần cải thiện title/meta/internal link/on-page
    là có thể lên top 3-5, ROI cao nhất trong các quick win SEO.
    """
    conn.row_factory = sqlite3.Row
    end = _latest_date(conn)
    if not end:
        return {"days": days, "position_range": [min_position, max_position], "min_impressions": min_impressions, "keywords_found": 0, "keywords": []}

    rows = conn.execute(
        """
        SELECT keyword,
               SUM(clicks) clicks,
               SUM(impressions) impressions,
               ROUND(100.0 * SUM(clicks) / NULLIF(SUM(impressions), 0), 2) ctr,
               ROUND(SUM(position * impressions) / NULLIF(SUM(impressions), 0), 2) avg_position,
               MAX(page) landing_page
        FROM fact_search_daily
        WHERE date >= date(?, ?)
        GROUP BY keyword
        HAVING SUM(impressions) >= ?
           AND SUM(position * impressions) / NULLIF(SUM(impressions), 0) >= ?
           AND SUM(position * impressions) / NULLIF(SUM(impressions), 0) <= ?
        ORDER BY impressions DESC
        LIMIT ?
        """,
        (end, f"-{days} days", min_impressions, min_position, max_position, limit * 4),
    ).fetchall()

    results = []
    for r in rows:
        pos = r["avg_position"] or 0
        expected = POSITION_BENCHMARK_CTR.get(int(round(pos)), 1.0)
        ctr = r["ctr"] or 0.0
        ctr_gap = round(expected - ctr, 2)
        # Lọc CTR thấp: hoặc thấp hơn benchmark vị trí, hoặc dưới ngưỡng tuyệt đối
        is_low = (max_ctr_pct is not None and ctr <= max_ctr_pct) or ctr_gap >= 0.5
        if not is_low:
            continue
        item = dict(r)
        item["expected_ctr_pct"] = expected
        item["ctr_gap_pct"] = ctr_gap
        item["potential_clicks_lift"] = int(round(
            (r["impressions"] or 0) * max(ctr_gap, 0) / 100.0))
        results.append(item)
        if len(results) >= limit:
            break

    return {
        "days": days,
        "position_range": [min_position, max_position],
        "min_impressions": min_impressions,
        "keywords_found": len(results),
        "keywords": results,
        "note": "Striking distance = hạng 4-20 + impressions cao + CTR dưới kỳ vọng vị trí. "
                "Ưu tiên sửa title/meta description và bổ sung internal link trước khi viết mới.",
    }


def find_content_decay(
    conn: sqlite3.Connection,
    window_days: int = 28,
    min_prev_clicks: int = 20,
    min_impressions: int = 50,
    min_clicks_drop_pct: float = 30.0,
    max_position_worsen: float = 3.0,
    limit: int = 50,
) -> dict[str, Any]:
    """Phát hiện URL tụt clicks/position giữa kỳ hiện tại và kỳ trước (mỗi kỳ window_days).

    So sánh 2 kỳ liền kề: clicks giảm >= min_clicks_drop_pct% HOẶC position xấu đi
    >= max_position_worsen, với impressions kỳ này vẫn đủ lớn (loại trừ trang chết).
    """
    conn.row_factory = sqlite3.Row
    # Xác định mốc: end = ngày max có data, cur = [end-2w+1, end], prev = [end-4w+1, end-2w]
    end_row = conn.execute("SELECT MAX(date) FROM fact_search_daily").fetchone()
    end = end_row[0] if end_row else None
    if not end:
        return {"error": "fact_search_daily trống", "pages": []}

    agg = """
        SELECT page,
               SUM(CASE WHEN date >= date(?, ?) THEN clicks ELSE 0 END) cur_clicks,
               SUM(CASE WHEN date >= date(?, ?) THEN impressions ELSE 0 END) cur_imps,
               SUM(CASE WHEN date >= date(?, ?) THEN position * impressions ELSE 0 END)
                 / NULLIF(SUM(CASE WHEN date >= date(?, ?) THEN impressions ELSE 0 END), 0) cur_pos,
               SUM(CASE WHEN date < date(?, ?) THEN clicks ELSE 0 END) prev_clicks,
               SUM(CASE WHEN date < date(?, ?) THEN impressions ELSE 0 END) prev_imps,
               SUM(CASE WHEN date < date(?, ?) THEN position * impressions ELSE 0 END)
                 / NULLIF(SUM(CASE WHEN date < date(?, ?) THEN impressions ELSE 0 END), 0) prev_pos
        FROM fact_search_daily
        WHERE date >= date(?, ?)
          AND page != ''
        GROUP BY page
    """
    span = f"-{2 * window_days} days"
    cur_start = f"-{window_days} days"
    # cur = [end-window_days, end], prev = [end-2*window_days, end-window_days)
    params = (
        end, cur_start,          # cur clicks
        end, cur_start,          # cur imps
        end, cur_start, end, cur_start,  # cur pos
        end, cur_start,          # prev clicks
        end, cur_start,          # prev imps
        end, cur_start, end, cur_start,  # prev pos
        end, span,               # WHERE
    )
    rows = conn.execute(agg, params).fetchall()

    results = []
    for r in rows:
        prev_clicks = r["prev_clicks"] or 0
        cur_clicks = r["cur_clicks"] or 0
        cur_imps = r["cur_imps"] or 0
        prev_imps = r["prev_imps"] or 0
        if prev_clicks < min_prev_clicks or cur_imps < min_impressions:
            continue
        clicks_drop_pct = round((prev_clicks - cur_clicks) / prev_clicks * 100, 1)
        pos_worsen = round((r["cur_pos"] or 0) - (r["prev_pos"] or 0), 2)
        if clicks_drop_pct < min_clicks_drop_pct and pos_worsen < max_position_worsen:
            continue
        # Loại seasonal: nếu impressions sập tương ứng thì là mất demand, không phải decay nội dung
        imps_drop_pct = round((prev_imps - cur_imps) / prev_imps * 100, 1) if prev_imps else 0
        demand_collapse = imps_drop_pct >= 50
        results.append({
            "page": r["page"],
            "cur_clicks": cur_clicks,
            "prev_clicks": prev_clicks,
            "clicks_drop_pct": clicks_drop_pct,
            "cur_position": round(r["cur_pos"] or 0, 2),
            "prev_position": round(r["prev_pos"] or 0, 2),
            "position_worsen": pos_worsen,
            "cur_impressions": cur_imps,
            "impressions_drop_pct": imps_drop_pct,
            "demand_collapse_suspected": demand_collapse,
            "recommendation": (
                "Kiểm tra Google Search updates (check_search_updates) trước - có thể là update thuật toán."
                if demand_collapse else
                "Content Refresh: cập nhật số liệu, mở rộng intent coverage, refresh title/meta, "
                "bổ sung internal link từ trang đang mạnh."
            ),
        })
    results.sort(key=lambda x: (x["demand_collapse_suspected"], -x["clicks_drop_pct"]))

    return {
        "window_days": window_days,
        "period_end": end,
        "pages_found": len(results[:limit]),
        "pages": results[:limit],
        "note": "Decay = clicks tụt >= ngưỡng HOẶC position xấu đi trong khi impressions còn. "
                "Trang demand_collapse_suspected=true cần check algorithm update trước khi refresh.",
    }


def generate_content_brief(
    conn: sqlite3.Connection,
    topic: str,
    feature_key: str = "",
    days: int = 28,
    limit: int = 30,
) -> dict[str, Any]:
    """Dàn ý bài viết bám sát câu hỏi tìm kiếm thực + nỗi đau khách hàng trong memory.

    Nguồn dữ liệu (không gọi LLM - deterministic assembly):
    - recall_memory: customer insights liên quan topic/feature (nỗi đau thật).
    - fact_search_daily: keyword đang có impressions, striking distance, câu hỏi long-tail.
    - cannibalization/decay liên quan topic để tránh viết trùng URL.
    """
    from .memory import recall_memory

    conn.row_factory = sqlite3.Row
    topic_l = topic.strip().lower()
    tokens = [t for t in topic_l.split() if len(t) >= 3]

    memory = recall_memory(
        conn, query=topic, feature_key=feature_key, node_types=["insight"], limit=8,
    )
    insights = [
        {
            "pain_point": s.get("title"),
            "summary": s.get("summary"),
            "node_id": s.get("node_id"),
        }
        for s in (memory.get("seeds") or []) + (memory.get("neighbors") or [])
        if s.get("node_type") == "insight"
    ][:8]

    # Keyword liên quan topic trong kỳ (khớp mềm theo số token trùng + impressions)
    end = _latest_date(conn)
    keywords = []
    if end and tokens:
        like_clauses = " OR ".join(["LOWER(keyword) LIKE ?"] * len(tokens))
        score_expr = " + ".join(["CASE WHEN LOWER(keyword) LIKE ? THEN 1 ELSE 0 END"] * len(tokens))
        token_params = [f"%{t}%" for t in tokens]
        kw_rows = conn.execute(
            f"""
            SELECT keyword,
                   SUM(clicks) clicks, SUM(impressions) impressions,
                   ROUND(100.0 * SUM(clicks) / NULLIF(SUM(impressions), 0), 2) ctr,
                   ROUND(SUM(position * impressions) / NULLIF(SUM(impressions), 0), 2) avg_position,
                   MAX(page) landing_page,
                   ({score_expr}) AS match_score
            FROM fact_search_daily
            WHERE date >= date(?, ?) AND ({like_clauses})
            GROUP BY keyword
            ORDER BY match_score DESC, impressions DESC
            LIMIT ?
            """,
            token_params + [end, f"-{days} days"] + token_params + [limit],
        ).fetchall()
        keywords = [dict(r) for r in kw_rows]

    questions = [
        k for k in keywords
        if any(w in k["keyword"].lower() for w in
               ("như thế nào", "là gì", "bao nhiêu", "ở đâu", "tại sao", "hướng dẫn",
                "cách", "what", "how", "why", "best", "vs", "hoặc"))
    ][:10]

    # Cannibalization/decay liên quan topic -> cảnh báo tránh viết trùng
    cannibal = find_seo_cannibalization(conn, days=days, limit=20)
    decay = find_content_decay(conn, window_days=days, limit=20)
    related_cannibal = [
        c for c in cannibal.get("keywords", [])
        if tokens and any(t in c["keyword"].lower() for t in tokens)
    ]
    related_decay = [
        p for p in decay.get("pages", [])
        if tokens and any(t in str(p.get("page", "")).lower() for t in tokens)
    ]

    outline = {
        "title_suggestions": [],
        "sections": [],
        "questions_to_answer": [q["keyword"] for q in questions],
        "pain_points": [i["pain_point"] for i in insights if i.get("pain_point")],
        "evidence_quotes": [
            i["summary"] for i in insights if i.get("summary")
        ][:5],
        "internal_links_candidates": sorted({
            k["landing_page"] for k in keywords if k.get("landing_page")
        } - {""})[:10],
        "cannibalization_warnings": related_cannibal[:5],
        "decay_refresh_candidates": related_decay[:5],
    }

    # Title suggestions từ keyword impressions cao nhất
    for k in keywords[:5]:
        outline["title_suggestions"].append({
            "keyword": k["keyword"],
            "impressions": k["impressions"],
            "avg_position": k["avg_position"],
        })

    # Sections gợi ý theo intent phân cụm
    informational = [k["keyword"] for k in keywords if k["avg_position"] and k["avg_position"] > 5][:5]
    commercial = [k["keyword"] for k in keywords if k["avg_position"] and k["avg_position"] <= 5][:5]
    outline["sections"] = [
        {"section": "Mở bài - trả lời trực tiếp câu hỏi chính", "target_keywords": commercial[:3]},
        {"section": "Giải thích khái niệm / bối cảnh", "target_keywords": informational[:3]},
        {"section": "So sánh / lựa chọn / bảng giá (nếu có intent thương mại)", "target_keywords": commercial[:3]},
        {"section": "Câu hỏi thường gặp (FAQ) - map schema FAQPage", "target_keywords": [q["keyword"] for q in questions[:5]]},
        {"section": "Kết luận + CTA chuyển đổi chính", "target_keywords": []},
    ]

    return {
        "topic": topic,
        "feature_key": feature_key or None,
        "days": days,
        "data_sources": {
            "memory_insights": len(insights),
            "keywords_matched": len(keywords),
            "questions_found": len(questions),
        },
        "insights": insights,
        "top_keywords": keywords[:15],
        "outline": outline,
        "note": "Brief deterministic từ GSC + memory. Đưa outline cho route 'content_draft' "
                "(llm_client) để viết bài hoàn chỉnh khi eval route đã passed.",
    }
