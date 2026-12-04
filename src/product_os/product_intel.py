"""Product Intelligence - tổng hợp evidence từ Data Mart + Memory Graph.

3 capability Phase 2:
- feature_intelligence: sức khỏe funnel từng feature + link insight/decision
- generate_prd_brief: assemble evidence -> dàn ý PRD deterministic
- recommend_initiatives: decision engine - signals -> initiative ứng viên RICE
"""

from __future__ import annotations

import sqlite3
from typing import Any

from .gsc_growth import (
    find_content_decay,
    find_seo_cannibalization,
    find_striking_distance,
)
from .memory import recall_memory


def _latest_date(conn: sqlite3.Connection, table: str = "fact_funnel_daily") -> str | None:
    try:
        row = conn.execute(f"SELECT MAX(date) FROM {table}").fetchone()
        return row[0] if row and row[0] else None
    except sqlite3.Error:
        return None


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def feature_intelligence(conn: sqlite3.Connection, days: int = 28) -> dict:
    """Sức khỏe funnel theo feature: CVR từng bước, trend vs kỳ trước, evidence liên quan.

    Trả về mỗi feature: visits/engagements/conversions/value_events/revenue kỳ này,
    cvr_to_conversion, delta visits vs kỳ trước, số insight + decision gắn qua graph.
    """
    conn.row_factory = sqlite3.Row
    end = _latest_date(conn)
    if not end:
        return {"days": days, "period_end": None, "features": [], "summary": {}}

    rows = conn.execute(
        """
        WITH cur AS (
            SELECT feature_id,
                   SUM(step_1_visits) v1, SUM(step_2_engagements) v2,
                   SUM(step_3_conversions) v3, SUM(step_4_value_events) v4,
                   SUM(revenue_vnd) rev
            FROM fact_funnel_daily
            WHERE date > date(?, ?) AND date <= ?
            GROUP BY feature_id
        ), prev AS (
            SELECT feature_id, SUM(step_1_visits) v1
            FROM fact_funnel_daily
            WHERE date > date(?, ?) AND date <= date(?, ?)
            GROUP BY feature_id
        )
        SELECT f.feature_id, f.feature_name, f.category, f.zone, f.status,
               COALESCE(c.v1,0) v1, COALESCE(c.v2,0) v2,
               COALESCE(c.v3,0) v3, COALESCE(c.v4,0) v4,
               COALESCE(c.rev,0) revenue,
               COALESCE(p.v1,0) prev_v1
        FROM dim_features f
        LEFT JOIN cur c ON c.feature_id = f.feature_id
        LEFT JOIN prev p ON p.feature_id = f.feature_id
        ORDER BY v1 DESC
        """,
        (end, f"-{days} days", end,
         end, f"-{days * 2} days", end, f"-{days} days"),
    ).fetchall()

    # Evidence counts từ memory graph (AFFECTS edge: insight/decision -> feature)
    edge_counts: dict[str, dict[str, int]] = {}
    if _table_exists(conn, "memory_edges") and _table_exists(conn, "memory_nodes"):
        for r in conn.execute(
            """
            SELECT e.dst_node AS feat, n.node_type, COUNT(*) c
            FROM memory_edges e
            JOIN memory_nodes n ON n.node_id = e.src_node
            WHERE e.dst_node LIKE 'feature:%'
            GROUP BY e.dst_node, n.node_type
            """
        ).fetchall():
            d = edge_counts.setdefault(r["feat"], {})
            d[r["node_type"]] = r["c"]

    features = []
    totals = {"visits": 0, "conversions": 0, "revenue": 0.0}
    for r in rows:
        v1, v3, rev = r["v1"], r["v3"], r["revenue"]
        prev_v1 = r["prev_v1"]
        visits_delta_pct = (
            round((v1 - prev_v1) / prev_v1 * 100, 1) if prev_v1 else None
        )
        cvr = round(v3 / v1 * 100, 2) if v1 else 0.0
        eng_rate = round(r["v2"] / v1 * 100, 1) if v1 else 0.0
        feat_id = r["feature_id"]
        ev = edge_counts.get(f"feature:{feat_id}", {})
        features.append({
            "feature_id": feat_id,
            "feature_name": r["feature_name"],
            "category": r["category"],
            "zone": r["zone"],
            "status": r["status"],
            "visits": v1,
            "engagements": r["v2"],
            "conversions": v3,
            "value_events": r["v4"],
            "revenue": rev,
            "engagement_rate_pct": eng_rate,
            "cvr_to_conversion_pct": cvr,
            "visits_delta_pct": visits_delta_pct,
            "insights_linked": ev.get("insight", 0) + ev.get("jtbd", 0),
            "decisions_linked": ev.get("decision", 0),
        })
        totals["visits"] += v1
        totals["conversions"] += v3
        totals["revenue"] += rev

    totals["cvr_pct"] = round(totals["conversions"] / totals["visits"] * 100, 2) if totals["visits"] else 0.0
    return {
        "days": days,
        "period_end": end,
        "features": features,
        "summary": totals,
        "note": "CVR = conversions/visits trong kỳ; visits_delta so với kỳ liền trước cùng độ dài",
    }


def generate_prd_brief(conn: sqlite3.Connection, problem: str, feature_key: str = "", days: int = 28) -> dict:
    """Assemble evidence -> dàn ý PRD deterministic (không gọi LLM).

    Nguồn evidence: memory graph (insight/jtbd/decision liên quan),
    GSC keywords + striking distance + decay, funnel feature nếu có feature_key.
    """
    tokens = [t for t in problem.lower().split() if len(t) > 2][:8]
    query = " ".join(tokens) if tokens else problem

    # Memory evidence
    mem = recall_memory(conn, query=query, feature_key=feature_key,
                        node_types=["insight", "jtbd", "decision"], limit=8)
    # Evidence nằm ở cả seeds (khớp query) lẫn neighbors (liên kết graph tới feature)
    all_nodes = list(mem["seeds"]) + list(mem["neighbors"])
    insights = [s for s in all_nodes if s.get("node_type") == "insight"]
    jtbds = [s for s in all_nodes if s.get("node_type") == "jtbd"]
    decisions = [s for s in all_nodes if s.get("node_type") == "decision"]

    # Search evidence
    kw_rows = []
    if _table_exists(conn, "fact_search_daily"):
        like = " OR ".join(["LOWER(keyword) LIKE ?"] * len(tokens)) if tokens else "1=0"
        params: list[Any] = [f"%{t}%" for t in tokens] + [f"-{days} days"]
        try:
            kw_rows = [dict(r) for r in conn.execute(
                f"""
                SELECT keyword, SUM(clicks) clicks, SUM(impressions) impressions,
                       ROUND(100.0*SUM(clicks)/NULLIF(SUM(impressions),0),2) ctr,
                       ROUND(SUM(position*impressions)/NULLIF(SUM(impressions),0),2) avg_position
                FROM fact_search_daily
                WHERE date >= date('now', ?) AND ({like})
                GROUP BY keyword ORDER BY impressions DESC LIMIT 10
                """,
                params,
            ).fetchall()]
        except sqlite3.Error:
            kw_rows = []

    striking = find_striking_distance(conn, days=days, limit=5) if _table_exists(conn, "fact_search_daily") else {"keywords": []}
    decay = find_content_decay(conn, limit=5) if _table_exists(conn, "fact_search_daily") else {"pages": []}

    # Funnel baseline nếu có feature
    feature_block = None
    if feature_key and _table_exists(conn, "fact_funnel_daily"):
        fi = feature_intelligence(conn, days=days)
        feature_block = next((f for f in fi["features"] if f["feature_id"] == feature_key), None)

    # Dàn ý PRD
    problem_keywords = [k["keyword"] for k in kw_rows[:5]]
    outline = {
        "problem_statement": problem,
        "jtbd_hypothesis": [
            {"situation": _field(j["summary"], "Situation"),
             "motivation": _field(j["summary"], "Motivation"),
             "outcome": _field(j["summary"], "Outcome")}
            for j in jtbds[:3]
        ],
        "evidence": {
            "customer_insights": [
                {"pain_point": s["title"], "summary": s["summary"][:300]}
                for s in insights[:5]
            ],
            "related_decisions": [
                {"title": s["title"], "summary": s["summary"][:300]}
                for s in decisions[:3]
            ],
        },
        "search_demand": {
            "matched_keywords": kw_rows[:8],
            "striking_distance_opportunities": striking.get("keywords", [])[:5],
            "decaying_pages": decay.get("pages", [])[:5],
        },
        "current_baseline": feature_block,
        "sections": [
            {"section": "Problem & JTBD", "evidence": "insights + jtbd nodes"},
            {"section": "User stories / flows", "evidence": "từ JTBD outcome + workaround"},
            {"section": "Success metrics", "evidence": "feature funnel CVR + GSC clicks mục tiêu"},
            {"section": "Scope & phasing", "evidence": "striking distance = quick win SEO trước"},
            {"section": "Risks & open questions", "evidence": "decisions SUPERSEDED + decay pages"},
        ],
        "target_keywords": problem_keywords,
    }

    return {
        "problem": problem,
        "feature_key": feature_key,
        "days": days,
        "evidence_counts": {
            "insights": len(insights), "jtbds": len(jtbds),
            "decisions": len(decisions), "keywords": len(kw_rows),
        },
        "outline": outline,
        "caveat": "Dàn ý deterministic từ evidence trong Data Mart/Memory - cần người review và bổ sung context kinh doanh trước khi thành PRD.",
    }


def _field(summary: str, label: str) -> str:
    """Lấy giá trị 'Label: value' từ summary dạng 'A: x | B: y'."""
    for part in (summary or "").split(" | "):
        if part.startswith(f"{label}:"):
            return part.split(":", 1)[1].strip()
    return ""


def recommend_initiatives(conn: sqlite3.Connection, days: int = 28) -> dict:
    """Decision engine nhẹ: biến signals thành initiative ứng viên có RICE score.

    Signals: striking distance (SEO quick win), content decay (refresh),
    cannibalization (gộp intent), insight severity cao, feature CVR thấp.
    """
    candidates: list[dict] = []

    # 1. Striking distance -> SEO refresh initiative
    try:
        sd = find_striking_distance(conn, days=days, limit=10)
        kws = sd.get("keywords", [])
        if kws:
            lift = sum(k.get("potential_clicks_lift", 0) for k in kws)
            candidates.append({
                "name": f"SEO striking distance: tối ưu {len(kws)} keyword hạng 4-20",
                "source_signal": "striking_distance",
                "reach": int(sum(k.get("impressions", 0) for k in kws)),
                "impact": 4,
                "confidence": 8,
                "effort_weeks": 1,
                "evidence": {"keywords": [k["keyword"] for k in kws[:5]],
                             "potential_clicks_lift": int(lift)},
            })
    except Exception:
        pass

    # 2. Content decay -> refresh initiative
    try:
        dc = find_content_decay(conn, limit=10)
        pages = dc.get("pages", [])
        if pages:
            lost = sum(p.get("clicks_drop_pct", 0) for p in pages)
            candidates.append({
                "name": f"Content refresh: cứu {len(pages)} URL đang decay",
                "source_signal": "content_decay",
                "reach": int(sum(p.get("prev_clicks", 0) for p in pages)),
                "impact": 3,
                "confidence": 7,
                "effort_weeks": 1,
                "evidence": {"pages": [p["page"] for p in pages[:5]],
                             "avg_clicks_drop_pct": round(lost / len(pages), 1)},
            })
    except Exception:
        pass

    # 3. Cannibalization -> consolidation initiative
    try:
        ca = find_seo_cannibalization(conn, days=days, limit=5)
        kws = ca.get("keywords", [])
        if kws:
            candidates.append({
                "name": f"Gộp intent cannibalization: {len(kws)} keyword bị nhiều URL tranh",
                "source_signal": "cannibalization",
                "reach": int(sum(k.get("total_impressions", 0) for k in kws)),
                "impact": 3,
                "confidence": 6,
                "effort_weeks": 2,
                "evidence": {"keywords": [k["keyword"] for k in kws[:5]]},
            })
    except Exception:
        pass

    # 4. Feature CVR thấp -> product fix initiative
    try:
        fi = feature_intelligence(conn, days=days)
        weak = [f for f in fi["features"]
                if f["visits"] >= 100 and f["cvr_to_conversion_pct"] < 2.0]
        if weak:
            candidates.append({
                "name": f"Product fix: {len(weak)} feature có visits nhưng CVR < 2%",
                "source_signal": "feature_cvr_gap",
                "reach": int(sum(f["visits"] for f in weak)),
                "impact": 5,
                "confidence": 6,
                "effort_weeks": 3,
                "evidence": {"features": [
                    {"feature_id": f["feature_id"],
                     "cvr_pct": f["cvr_to_conversion_pct"],
                     "visits": f["visits"]} for f in weak[:5]]},
            })
    except Exception:
        pass

    # 5. Insight severity cao -> research/validation initiative
    try:
        if _table_exists(conn, "customer_insights"):
            rows = conn.execute(
                "SELECT pain_point, severity, segment FROM customer_insights "
                "WHERE severity >= 4 ORDER BY severity DESC LIMIT 5"
            ).fetchall()
            if rows:
                candidates.append({
                    "name": "Validate pain point severity cao từ customer insights",
                    "source_signal": "insight_severity",
                    "reach": len(rows) * 10,
                    "impact": 4,
                    "confidence": 5,
                    "effort_weeks": 1,
                    "evidence": {"top_pain_points": [
                        {"pain_point": r[0], "severity": r[1], "segment": r[2]}
                        for r in rows]},
                })
    except Exception:
        pass

    # RICE score
    for c in candidates:
        c["rice"] = round(
            c["reach"] * c["impact"] * (c["confidence"] / 10) / max(c["effort_weeks"], 0.5), 1
        )
    candidates.sort(key=lambda x: x["rice"], reverse=True)

    return {
        "days": days,
        "candidates": candidates,
        "note": "Initiative ứng viên deterministic từ signals - RICE score là heuristic, cần người chốt effort/confidence thật trước khi đưa vào initiatives.json",
    }
