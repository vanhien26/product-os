"""Phân tích giao thoa Paid Ads vs Organic Search (SEO) và sức khỏe Landing Page."""

from __future__ import annotations

import json
import sqlite3
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

GOOGLE_SEARCH_STATUS_URL = "https://status.search.google.com/incidents.json"


def _norm_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


def inspect_landing_page(ws: Path, landing_url: str) -> dict[str, Any]:
    """Kiểm tra URL đích trong reports/web_scan.json và reports/cwv.json."""
    target = _norm_url(landing_url)
    issues: list[dict[str, Any]] = []
    poor_cwv: list[str] = []

    scan_path = ws / "reports" / "web_scan.json"
    if scan_path.is_file():
        try:
            scan = json.loads(scan_path.read_text(encoding="utf-8"))
            for item in scan.get("issues", []):
                if _norm_url(str(item.get("url", ""))) != target:
                    continue
                sev = str(item.get("severity", "")).lower()
                code = str(item.get("code", "")).lower()
                if sev in ("critical", "high") or code in ("http_error", "noindex"):
                    issues.append({
                        "code": item.get("code"),
                        "severity": item.get("severity"),
                        "message": item.get("message", ""),
                    })
        except (OSError, ValueError):
            pass

    cwv_path = ws / "reports" / "cwv.json"
    if cwv_path.is_file():
        try:
            cwv = json.loads(cwv_path.read_text(encoding="utf-8"))
            for res in cwv.get("results", []):
                if not res.get("ok") or _norm_url(str(res.get("url", ""))) != target:
                    continue
                lab = res.get("lab") or {}
                for metric in ("lcp", "inp", "cls"):
                    if (lab.get(metric) or {}).get("verdict") == "poor":
                        poor_cwv.append(metric.upper())
        except (OSError, ValueError):
            pass

    healthy = not issues and not poor_cwv
    return {
        "url": landing_url,
        "healthy": healthy,
        "scan_issues": issues,
        "poor_cwv": poor_cwv,
    }


def analyze_paid_organic_overlap(
    conn: sqlite3.Connection,
    top_rank_threshold: float = 3.0,
    limit: int = 20,
) -> dict[str, Any]:
    """Đối chiếu từ khóa Top Organic (GSC) với chiến dịch Ads đang chi tiền."""
    conn.row_factory = sqlite3.Row
    top_organic: list[dict[str, Any]] = []
    campaigns: list[dict[str, Any]] = []

    try:
        top_organic = [
            dict(r)
            for r in conn.execute(
                """
                SELECT keyword,
                       ROUND(AVG(position), 2) AS avg_position,
                       SUM(clicks) AS organic_clicks,
                       SUM(impressions) AS organic_impressions,
                       MAX(page) AS landing_page
                FROM fact_search_daily
                GROUP BY keyword
                HAVING AVG(position) > 0 AND AVG(position) <= ?
                ORDER BY organic_clicks DESC
                LIMIT ?
                """,
                (top_rank_threshold, max(limit * 3, 50)),
            ).fetchall()
        ]
    except sqlite3.Error:
        top_organic = []

    try:
        campaigns = [
            dict(r)
            for r in conn.execute(
                """
                SELECT source, campaign_name, adset_name,
                       SUM(spend) AS spend,
                       SUM(clicks) AS paid_clicks,
                       SUM(conversions) AS conversions
                FROM fact_ads_daily
                GROUP BY source, campaign_name, adset_name
                HAVING SUM(spend) > 0
                ORDER BY spend DESC
                LIMIT ?
                """,
                (max(limit * 3, 50),),
            ).fetchall()
        ]
    except sqlite3.Error:
        campaigns = []

    overlaps: list[dict[str, Any]] = []
    for org in top_organic:
        kw = str(org["keyword"]).strip().lower()
        if not kw:
            continue
        kw_tokens = [t for t in kw.split() if len(t) >= 2]
        for camp in campaigns:
            hay = f"{camp.get('campaign_name', '')} {camp.get('adset_name', '')}".lower()
            if kw in hay or (kw_tokens and all(t in hay for t in kw_tokens)):
                overlaps.append({
                    "keyword": org["keyword"],
                    "avg_position": org["avg_position"],
                    "organic_clicks": org["organic_clicks"],
                    "landing_page": org["landing_page"],
                    "ads_source": camp["source"],
                    "campaign_name": camp["campaign_name"],
                    "adset_name": camp["adset_name"],
                    "ad_spend": camp["spend"],
                    "paid_clicks": camp["paid_clicks"],
                })
                if len(overlaps) >= limit:
                    break
        if len(overlaps) >= limit:
            break

    return {
        "top_rank_threshold": top_rank_threshold,
        "top_organic_count": len(top_organic),
        "active_campaigns_count": len(campaigns),
        "overlap_count": len(overlaps),
        "overlaps": overlaps,
    }


def filter_recent_search_updates(
    incidents: list[dict[str, Any]], days: int = 30, now: datetime | None = None
) -> list[dict[str, Any]]:
    """Lọc các Google Search updates (Core/Spam/Ranking/Indexing) trong `days` ngày gần nhất."""
    ref = now or datetime.now(timezone.utc)
    cutoff = ref - timedelta(days=days)
    recent: list[dict[str, Any]] = []
    for inc in incidents:
        if not isinstance(inc, dict):
            continue
        begin_raw = str(inc.get("begin") or inc.get("created") or "").strip()
        if not begin_raw:
            continue
        try:
            begin_dt = datetime.fromisoformat(begin_raw.replace("Z", "+00:00"))
            if begin_dt.tzinfo is None:
                begin_dt = begin_dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        end_raw = inc.get("end")
        ongoing = not end_raw
        if ongoing or begin_dt >= cutoff:
            recent.append({
                "id": inc.get("id", ""),
                "service_name": inc.get("service_name", ""),
                "summary": inc.get("external_desc") or inc.get("service_name") or "",
                "begin": begin_raw[:10],
                "end": str(end_raw)[:10] if end_raw else "ONGOING",
                "ongoing": ongoing,
            })
    recent.sort(key=lambda x: x["begin"], reverse=True)
    return recent


def fetch_google_search_updates(
    days: int = 30, timeout: float = 4.0, feed_url: str = GOOGLE_SEARCH_STATUS_URL
) -> dict[str, Any]:
    """Lấy danh sách Google Search updates từ Google Search Status Dashboard."""
    try:
        req = urllib.request.Request(
            feed_url, headers={"User-Agent": "ProductOS/1.0"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if not isinstance(data, list):
            data = []
        updates = filter_recent_search_updates(data, days=days)
        return {"ok": True, "days": days, "count": len(updates), "updates": updates}
    except Exception as e:
        return {"ok": False, "days": days, "count": 0, "updates": [], "error": str(e)}
