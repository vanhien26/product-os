"""Phân tích giao thoa Paid Ads vs Organic Search (SEO) và sức khỏe Landing Page.

Nguyên tắc:
- Landing Page Guard dùng 3 trạng thái HEALTHY / UNHEALTHY / UNKNOWN.
  Thiếu dữ liệu hoặc dữ liệu quá cũ KHÔNG đồng nghĩa trang khỏe - trả UNKNOWN.
- Paid-Organic Overlap chỉ là TÍN HIỆU giao thoa từ khóa, không phải phép đo
  Incremental Ads Value hay kết luận cannibalization.
"""

from __future__ import annotations

import json
import sqlite3
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

GOOGLE_SEARCH_STATUS_URL = "https://status.search.google.com/incidents.json"

LP_GUARD_MAX_AGE_DAYS = 14


def _norm_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


def _parse_ts(raw: Any) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


def _report_freshness(path: Path, ts_key: str,
                      max_age_days: int) -> tuple[bool, dict[str, Any]]:
    """Đọc timestamp của report; trả (fresh, info). fresh=False khi thiếu file,
    thiếu timestamp hoặc timestamp cũ hơn max_age_days."""
    if not path.is_file():
        return False, {"file": path.name, "present": False, "fresh": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, {"file": path.name, "present": True, "fresh": False,
                       "error": "unreadable"}
    ts = _parse_ts(data.get(ts_key))
    info = {
        "file": path.name,
        "present": True,
        "timestamp": data.get(ts_key),
        "fresh": False,
    }
    if ts is None:
        info["error"] = "missing_timestamp"
        return False, info
    age_days = (datetime.now(timezone.utc) - ts).days
    info["age_days"] = age_days
    info["fresh"] = age_days <= max_age_days
    return info["fresh"], info


def inspect_landing_page(ws: Path, landing_url: str,
                         max_age_days: int = LP_GUARD_MAX_AGE_DAYS) -> dict[str, Any]:
    """Kiểm tra URL đích trong reports/web_scan.json và reports/cwv.json.

    Trả status 3 trạng thái:
    - UNHEALTHY: phát hiện issue critical/high hoặc CWV poor trong dữ liệu còn hạn.
    - HEALTHY: scan còn hạn VÀ url nằm trong pages đã crawl, không issue;
      cwv còn hạn VÀ url có kết quả ok, không metric poor.
    - UNKNOWN: thiếu report, report cũ hơn max_age_days, hoặc url chưa được
      kiểm tra trong report còn hạn. Guard phải block hoặc yêu cầu approval.
    """
    target = _norm_url(landing_url)
    issues: list[dict[str, Any]] = []
    poor_cwv: list[str] = []
    reasons: list[str] = []

    scan_fresh, scan_info = _report_freshness(
        ws / "reports" / "web_scan.json", "scanned_at", max_age_days)
    scan_url_seen = False

    if scan_fresh:
        try:
            scan = json.loads((ws / "reports" / "web_scan.json").read_text(encoding="utf-8"))
            for pg in scan.get("pages", []):
                if _norm_url(str(pg.get("url", ""))) == target:
                    scan_url_seen = True
                    break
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
            scan_info["fresh"] = False
            scan_info["error"] = "unreadable"
    else:
        reasons.append("web_scan.json missing/stale/unreadable")

    cwv_fresh, cwv_info = _report_freshness(
        ws / "reports" / "cwv.json", "generated_at", max_age_days)
    cwv_url_seen = False

    if cwv_fresh:
        try:
            cwv = json.loads((ws / "reports" / "cwv.json").read_text(encoding="utf-8"))
            for res in cwv.get("results", []):
                if _norm_url(str(res.get("url", ""))) != target:
                    continue
                cwv_url_seen = True
                if not res.get("ok"):
                    continue
                lab = res.get("lab") or {}
                for metric in ("lcp", "inp", "cls"):
                    if (lab.get(metric) or {}).get("verdict") == "poor":
                        poor_cwv.append(metric.upper())
        except (OSError, ValueError):
            cwv_info["fresh"] = False
            cwv_info["error"] = "unreadable"
    else:
        reasons.append("cwv.json missing/stale/unreadable")

    if issues or poor_cwv:
        status = "UNHEALTHY"
    elif scan_url_seen and cwv_url_seen:
        status = "HEALTHY"
    else:
        status = "UNKNOWN"
        if scan_fresh and not scan_url_seen:
            reasons.append("url chưa có trong pages của web_scan.json")
        if cwv_fresh and not cwv_url_seen:
            reasons.append("url chưa có kết quả trong cwv.json")

    return {
        "url": landing_url,
        "status": status,
        "healthy": status == "HEALTHY",
        "scan_issues": issues,
        "poor_cwv": poor_cwv,
        "reasons": reasons,
        "max_age_days": max_age_days,
        "scan": scan_info,
        "cwv": cwv_info,
    }


def _max_date(conn: sqlite3.Connection, table: str) -> str | None:
    try:
        row = conn.execute(f"SELECT MAX(date) FROM {table}").fetchone()
        return row[0] if row else None
    except sqlite3.Error:
        return None


def _window_clause(max_date: str | None, days: int) -> tuple[str, list[Any]]:
    """WHERE date trong `days` ngày tính lùi từ MAX(date) của bảng (neo dữ liệu
    thật, không phụ thuộc đồng hồ hệ thống)."""
    if not max_date or days <= 0:
        return "", []
    return "WHERE date >= date(?, ?) AND date <= ?", [max_date, f"-{days - 1} days", max_date]


def _classify_match(keyword: str, hay: str) -> tuple[str, str]:
    """Phân loại mức độ khớp keyword với tên campaign/adset.

    Trả (match_type, confidence):
    - exact: keyword trùng toàn bộ text campaign -> high
    - phrase: keyword là substring của campaign text -> medium
    - token_overlap: mọi token keyword xuất hiện rời rạc -> low
    """
    kw = " ".join(keyword.strip().lower().split())
    h = " ".join(hay.lower().split())
    if kw and kw == h:
        return "exact", "high"
    if kw and kw in h:
        return "phrase", "medium"
    tokens = [t for t in kw.split() if len(t) >= 2]
    if tokens and all(t in h for t in tokens):
        return "token_overlap", "low"
    return "", ""


def analyze_paid_organic_overlap(
    conn: sqlite3.Connection,
    top_rank_threshold: float = 3.0,
    limit: int = 20,
    days: int = 28,
) -> dict[str, Any]:
    """Paid-Organic Overlap Signal: đối chiếu từ khóa Top Organic (GSC) với
    chiến dịch Ads có chi tiêu trong `days` ngày gần nhất (neo theo MAX(date)).

    Đây là tín hiệu giao thoa từ khóa để review thủ công, KHÔNG phải phép đo
    Incremental Ads Value và không đủ cơ sở kết luận cannibalization.
    """
    conn.row_factory = sqlite3.Row

    search_max = _max_date(conn, "fact_search_daily")
    ads_max = _max_date(conn, "fact_ads_daily")
    s_where, s_params = _window_clause(search_max, days)
    a_where, a_params = _window_clause(ads_max, days)

    top_organic: list[dict[str, Any]] = []
    campaigns: list[dict[str, Any]] = []

    try:
        top_organic = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT keyword,
                       ROUND(AVG(position), 2) AS avg_position,
                       SUM(clicks) AS organic_clicks,
                       SUM(impressions) AS organic_impressions,
                       MAX(date) AS latest_date,
                       MAX(page) AS landing_page
                FROM fact_search_daily
                {s_where}
                GROUP BY keyword
                HAVING AVG(position) > 0 AND AVG(position) <= ?
                ORDER BY organic_clicks DESC
                LIMIT ?
                """,
                (*s_params, top_rank_threshold, max(limit * 3, 50)),
            ).fetchall()
        ]
    except sqlite3.Error:
        top_organic = []

    try:
        campaigns = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT source, campaign_name, adset_name,
                       SUM(spend) AS spend,
                       SUM(clicks) AS paid_clicks,
                       SUM(conversions) AS conversions,
                       MAX(date) AS latest_date
                FROM fact_ads_daily
                {a_where}
                GROUP BY source, campaign_name, adset_name
                HAVING SUM(spend) > 0
                ORDER BY spend DESC
                LIMIT ?
                """,
                (*a_params, max(limit * 3, 50)),
            ).fetchall()
        ]
    except sqlite3.Error:
        campaigns = []

    confidence_rank = {"high": 0, "medium": 1, "low": 2}
    overlaps: list[dict[str, Any]] = []
    for org in top_organic:
        kw = str(org["keyword"]).strip().lower()
        if not kw:
            continue
        for camp in campaigns:
            hay = f"{camp.get('campaign_name', '')} {camp.get('adset_name', '')}"
            match_type, confidence = _classify_match(kw, hay)
            if not match_type:
                continue
            overlaps.append({
                "keyword": org["keyword"],
                "avg_position": org["avg_position"],
                "organic_clicks": org["organic_clicks"],
                "organic_latest_date": org["latest_date"],
                "landing_page": org["landing_page"],
                "ads_source": camp["source"],
                "campaign_name": camp["campaign_name"],
                "adset_name": camp["adset_name"],
                "ad_spend": camp["spend"],
                "paid_clicks": camp["paid_clicks"],
                "ads_latest_date": camp["latest_date"],
                "match_type": match_type,
                "confidence": confidence,
            })

    overlaps.sort(key=lambda o: (confidence_rank.get(o["confidence"], 9),
                                 -(o["ad_spend"] or 0)))
    overlaps = overlaps[:limit]

    return {
        "signal": "paid_organic_overlap",
        "note": "Tín hiệu giao thoa từ khóa để review thủ công; không phải incremental ads value hay kết luận cannibalization.",
        "days": days,
        "search_window_end": search_max,
        "ads_window_end": ads_max,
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
