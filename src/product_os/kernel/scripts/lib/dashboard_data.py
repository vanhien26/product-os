"""Data gathering cho dashboard: đọc sqlite Data Mart + yaml/json SSOT."""

import json
import sqlite3
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _ws import WS_ROOT  # noqa: E402
REPO_ROOT = WS_ROOT
KNOW_REGISTRY = REPO_ROOT / "00_HARNESS_CORE" / "knowledge_registry.yaml"
KNOW_FRESHNESS = REPO_ROOT / "00_HARNESS_CORE" / "knowledge_freshness.json"
EVENT_MAP = REPO_ROOT / "packs" / "web-analytics" / "ga4_event_map.yaml"
INITIATIVES = REPO_ROOT / "08_DECISION_LOG" / "initiatives.json"
ACTION_QUEUE = REPO_ROOT / "reports" / "action_queue.json"
CWV_REPORT = REPO_ROOT / "reports" / "cwv.json"


def load_yaml(path: Path):
    if not path.is_file():
        return None
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_json(path: Path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def q(conn, sql, params=()):
    try:
        return conn.execute(sql, params).fetchall()
    except sqlite3.Error:
        return []


def q1(conn, sql, params=()):
    rows = q(conn, sql, params)
    return rows[0] if rows else None


# ---------------------------------------------------------------- data collect

def collect(cfg: dict, db_path: Path) -> dict:
    data = {"db_exists": db_path.is_file()}
    conn = sqlite3.connect(db_path) if db_path.is_file() else None
    if conn:
        conn.row_factory = sqlite3.Row

    # --- meta ---
    meta = {}
    if conn:
        for r in q(conn, "SELECT key, value FROM meta"):
            meta[r["key"]] = r["value"]
    data["meta"] = meta

    # --- funnel aggregate ---
    funnel = {"steps": [0, 0, 0, 0], "revenue": 0.0, "features": []}
    if conn:
        row = q1(conn, """SELECT SUM(step_1_visits) s1, SUM(step_2_engagements) s2,
                           SUM(step_3_conversions) s3, SUM(step_4_value_events) s4,
                           SUM(revenue_vnd) rev
                    FROM fact_funnel_daily""")
        if row:
            funnel["steps"] = [row["s1"] or 0, row["s2"] or 0,
                               row["s3"] or 0, row["s4"] or 0]
            funnel["revenue"] = row["rev"] or 0.0
        funnel["features"] = [dict(r) for r in q(conn, """
            SELECT f.feature_name, f.category, f.zone,
                   SUM(d.step_1_visits) v1, SUM(d.step_2_engagements) v2,
                   SUM(d.step_3_conversions) v3, SUM(d.step_4_value_events) v4,
                   SUM(d.revenue_vnd) rev
            FROM dim_features f LEFT JOIN fact_funnel_daily d
              ON f.feature_id = d.feature_id
            GROUP BY f.feature_id ORDER BY v1 DESC""")]
        # daily series for trend (last 30 days, visits)
        funnel["trend"] = [dict(r) for r in q(conn, """
            SELECT date, SUM(step_1_visits) v1, SUM(step_3_conversions) v3
            FROM fact_funnel_daily GROUP BY date ORDER BY date DESC LIMIT 30""")]
        funnel["trend"].reverse()
    data["funnel"] = funnel

    # --- search ---
    search = {"clicks": 0, "impressions": 0, "top": []}
    if conn:
        row = q1(conn, """SELECT SUM(clicks) c, SUM(impressions) i,
                           100.0 * SUM(clicks) / NULLIF(SUM(impressions), 0) ctr,
                           SUM(position * impressions) / NULLIF(SUM(impressions), 0) pos
                    FROM fact_search_daily""")
        if row:
            search.update({"clicks": row["c"] or 0, "impressions": row["i"] or 0,
                           "ctr": row["ctr"], "position": row["pos"]})
        search["top"] = [dict(r) for r in q(conn, """
            SELECT keyword, SUM(clicks) c, SUM(impressions) i
            FROM fact_search_daily GROUP BY keyword
            ORDER BY i DESC LIMIT 10""")]
    data["search"] = search

    # --- commerce ---
    commerce = {"orders": 0, "revenue": 0.0, "currency": "VND", "by_source": []}
    if conn:
        row = q1(conn, """SELECT SUM(orders) o, SUM(revenue) r,
                           MAX(currency) cur FROM fact_commerce_daily""")
        if row and (row["o"] or row["r"]):
            commerce.update({"orders": row["o"] or 0, "revenue": row["r"] or 0.0,
                             "currency": row["cur"] or "VND"})
        commerce["by_source"] = [dict(r) for r in q(conn, """
            SELECT source, SUM(orders) o, SUM(revenue) r, MAX(currency) cur
            FROM fact_commerce_daily GROUP BY source""")]
    data["commerce"] = commerce

    # --- decisions ---
    decisions = []
    if conn:
        decisions = [dict(r) for r in q(conn, """
            SELECT decision_name, metric_name, status, review_date,
                   baseline_val, target_val, actual_val
            FROM decision_audit_trail ORDER BY review_date""")]
    data["decisions"] = decisions

    # --- counts ---
    counts = {}
    if conn:
        for t in ("dim_features", "fact_funnel_daily", "fact_search_daily",
                  "fact_index_daily", "fact_ai_citations", "fact_commerce_daily",
                  "dim_search_demand", "decision_audit_trail"):
            try:
                row = q1(conn, f"SELECT COUNT(*) c FROM {t}")
                counts[t] = row["c"] if row else 0
            except sqlite3.Error:
                counts[t] = 0
    data["counts"] = counts

    # --- index coverage ---
    index_cov = {"total": 0, "passed": 0, "issues": []}
    if conn:
        try:
            latest_rows = q(conn, """
                SELECT f.url, f.verdict, f.coverage_state, f.date
                FROM fact_index_daily f
                INNER JOIN (
                    SELECT url, MAX(date) AS max_date
                    FROM fact_index_daily
                    GROUP BY url
                ) m ON f.url = m.url AND f.date = m.max_date
                ORDER BY f.date DESC, f.url ASC
            """)
            index_cov["total"] = len(latest_rows)
            index_cov["passed"] = sum(1 for r in latest_rows if r["verdict"] == "PASS")
            index_cov["issues"] = [
                dict(r) for r in latest_rows if r["verdict"] != "PASS"
            ][:15]
        except sqlite3.Error:
            pass
    data["index_coverage"] = index_cov
    if conn:
        conn.close()

    # --- cwv ---
    data["cwv"] = load_json(CWV_REPORT) or {}

    # --- knowledge ---
    fresh = load_json(KNOW_FRESHNESS)
    reg = load_yaml(KNOW_REGISTRY) or {}
    data["knowledge"] = {
        "summary": (fresh or {}).get("summary", {}),
        "entries": reg.get("entries", []),
        "freshness_sources": (fresh or {}).get("sources", []),
    }

    # --- event map ---
    em = load_yaml(EVENT_MAP) or {}
    data["event_map"] = {"revenue_metric": em.get("revenue_metric"),
                         "features": em.get("features", [])}

    # --- initiatives ---
    inits = load_json(INITIATIVES)
    if isinstance(inits, list):
        for it in inits:
            try:
                it["rice"] = round(
                    float(it.get("reach", 0)) * float(it.get("impact", 0))
                    * float(it.get("confidence", 0)) / max(float(it.get("effort_weeks", 1)), 0.1), 1)
            except (TypeError, ValueError):
                it["rice"] = None
        inits.sort(key=lambda x: (x.get("rice") or 0), reverse=True)
    data["initiatives"] = inits or []
    data["action_queue"] = load_json(ACTION_QUEUE) or {}
    return data
