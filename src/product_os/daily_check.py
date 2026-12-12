"""Daily ops check xuyên kênh cho Marketer: Web/Search + Ads + quyết định + phê duyệt.

Đọc read-only Data Mart, so kỳ hiện tại với kỳ trước cùng độ dài,
trả tín hiệu cần xử lý trong ngày. Không ghi dữ liệu, không gọi nền tảng ngoài.
"""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any


def _ro_connect(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    return row is not None


def _window_bounds(ref: date, days: int) -> tuple[date, date, date, date]:
    cur_end = ref
    cur_start = ref - timedelta(days=days - 1)
    prev_end = cur_start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=days - 1)
    return cur_start, cur_end, prev_start, prev_end


def _delta_pct(cur: float, prev: float) -> float | None:
    if prev == 0:
        return None
    return round((cur - prev) / prev * 100, 1)


def _ads_summary(conn: sqlite3.Connection, ref: date, days: int) -> list[dict]:
    if not _table_exists(conn, "fact_ads_daily"):
        return []
    cur_start, cur_end, prev_start, prev_end = _window_bounds(ref, days)
    rows = conn.execute(
        "SELECT source, "
        "COALESCE(SUM(CASE WHEN date BETWEEN ? AND ? THEN spend END),0), "
        "COALESCE(SUM(CASE WHEN date BETWEEN ? AND ? THEN spend END),0), "
        "COALESCE(SUM(CASE WHEN date BETWEEN ? AND ? THEN conversions END),0), "
        "COALESCE(SUM(CASE WHEN date BETWEEN ? AND ? THEN conversions END),0) "
        "FROM fact_ads_daily GROUP BY source",
        (cur_start.isoformat(), cur_end.isoformat(), prev_start.isoformat(), prev_end.isoformat(),
         cur_start.isoformat(), cur_end.isoformat(), prev_start.isoformat(), prev_end.isoformat()),
    ).fetchall()
    out = []
    for source, spend_cur, spend_prev, conv_cur, conv_prev in rows:
        cpa_cur = round(spend_cur / conv_cur, 2) if conv_cur else None
        cpa_prev = round(spend_prev / conv_prev, 2) if conv_prev else None
        out.append({
            "source": source,
            "spend": round(float(spend_cur), 2),
            "spend_prev": round(float(spend_prev), 2),
            "spend_delta_pct": _delta_pct(float(spend_cur), float(spend_prev)),
            "conversions": float(conv_cur),
            "cpa": cpa_cur,
            "cpa_prev": cpa_prev,
            "cpa_delta_pct": _delta_pct(cpa_cur or 0, cpa_prev or 0) if cpa_cur and cpa_prev else None,
        })
    return out


def _search_summary(conn: sqlite3.Connection, ref: date, days: int) -> dict:
    empty = {"clicks": 0, "clicks_prev": 0, "clicks_delta_pct": None,
             "impressions": 0, "impressions_prev": 0, "declining_keywords": []}
    if not _table_exists(conn, "fact_search_daily"):
        return empty
    cur_start, cur_end, prev_start, prev_end = _window_bounds(ref, days)
    row = conn.execute(
        "SELECT "
        "COALESCE(SUM(CASE WHEN date BETWEEN ? AND ? THEN clicks END),0), "
        "COALESCE(SUM(CASE WHEN date BETWEEN ? AND ? THEN clicks END),0), "
        "COALESCE(SUM(CASE WHEN date BETWEEN ? AND ? THEN impressions END),0), "
        "COALESCE(SUM(CASE WHEN date BETWEEN ? AND ? THEN impressions END),0) "
        "FROM fact_search_daily",
        (cur_start.isoformat(), cur_end.isoformat(), prev_start.isoformat(), prev_end.isoformat(),
         cur_start.isoformat(), cur_end.isoformat(), prev_start.isoformat(), prev_end.isoformat()),
    ).fetchone()
    clicks, clicks_prev, imps, imps_prev = (row or (0, 0, 0, 0))
    declining = conn.execute(
        "SELECT keyword, "
        "COALESCE(SUM(CASE WHEN date BETWEEN ? AND ? THEN clicks END),0) AS cur, "
        "COALESCE(SUM(CASE WHEN date BETWEEN ? AND ? THEN clicks END),0) AS prev "
        "FROM fact_search_daily GROUP BY keyword HAVING cur < prev AND prev >= 20 "
        "ORDER BY (prev - cur) DESC LIMIT 5",
        (cur_start.isoformat(), cur_end.isoformat(), prev_start.isoformat(), prev_end.isoformat()),
    ).fetchall()
    return {
        "clicks": int(clicks), "clicks_prev": int(clicks_prev),
        "clicks_delta_pct": _delta_pct(float(clicks), float(clicks_prev)),
        "impressions": int(imps), "impressions_prev": int(imps_prev),
        "declining_keywords": [
            {"keyword": k, "clicks": int(c), "clicks_prev": int(p)} for k, c, p in declining
        ],
    }


def build_daily_check(db_path: str | Path, days: int = 7) -> dict[str, Any]:
    """Tổng hợp trạng thái vận hành trong ngày từ Data Mart (read-only)."""
    db_path = Path(db_path)
    days = max(1, int(days))
    if not db_path.is_file():
        return {"ok": False, "error": f"Chưa có data mart: {db_path}. Chạy product-os setup trước.",
                "signals": ["Chưa có data mart: chạy product-os setup rồi ingest dữ liệu"]}
    conn = _ro_connect(db_path)
    try:
        meta: dict[str, str] = {}
        if _table_exists(conn, "meta"):
            meta = dict(conn.execute("SELECT key, value FROM meta").fetchall())

        ref: date = date.today()
        for table in ("fact_ads_daily", "fact_search_daily"):
            if _table_exists(conn, table):
                row = conn.execute(f"SELECT MAX(date) FROM {table}").fetchone()
                if row and row[0]:
                    try:
                        ref = max(ref, date.fromisoformat(str(row[0])[:10]))
                    except ValueError:
                        pass
        # Kỳ so sánh neo theo ngày dữ liệu mới nhất nếu dữ liệu cũ hơn hôm nay,
        # tránh báo cáo rỗng khi ingest chậm. Ghi rõ reference_date trong output.
        ads = _ads_summary(conn, ref, days)
        search = _search_summary(conn, ref, days)

        overdue: list[dict] = []
        if _table_exists(conn, "decision_audit_trail"):
            overdue = [
                {"id": r[0], "decision_name": r[1], "review_date": r[2]}
                for r in conn.execute(
                    "SELECT id, decision_name, review_date FROM decision_audit_trail "
                    "WHERE status='IN_PROGRESS' AND review_date < ? ORDER BY review_date",
                    (date.today().isoformat(),),
                ).fetchall()
            ]
        pending_approvals = 0
        if _table_exists(conn, "agent_approvals"):
            row = conn.execute(
                "SELECT COUNT(*) FROM agent_approvals WHERE status='PENDING'"
            ).fetchone()
            pending_approvals = int(row[0]) if row else 0
    finally:
        conn.close()

    signals: list[str] = []
    mode = meta.get("dataset_mode", "unknown")
    if mode != "real":
        signals.append(f"Dataset mode={mode}: chưa có dữ liệu thật để vận hành, chạy ingest trước")
    if not meta.get("last_ingest_at"):
        signals.append("Thiếu mốc last_ingest_at: độ mới dữ liệu chưa kiểm chứng được")
    for a in ads:
        d = a["spend_delta_pct"]
        if d is not None and abs(d) >= 30 and a["spend_prev"] > 0:
            signals.append(
                f"Ads {a['source']}: chi tiêu {d:+.1f}% so kỳ trước "
                f"({a['spend_prev']:,.0f} -> {a['spend']:,.0f}), CPA {a['cpa']} so {a['cpa_prev']}"
            )
    sd = search["clicks_delta_pct"]
    if sd is not None and abs(sd) >= 20 and search["clicks_prev"] >= 50:
        signals.append(
            f"Search: clicks {sd:+.1f}% so kỳ trước "
            f"({search['clicks_prev']:,} -> {search['clicks']:,})"
        )
    for kw in search["declining_keywords"][:3]:
        signals.append(
            f"Keyword tụt clicks: '{kw['keyword']}' {kw['clicks_prev']} -> {kw['clicks']}"
        )
    if overdue:
        signals.append(f"{len(overdue)} quyết định quá hạn review_date cần đối soát outcome")
    if pending_approvals:
        signals.append(f"{pending_approvals} approval đang chờ người duyệt (product-os approvals list)")

    return {
        "ok": True,
        "reference_date": ref.isoformat(),
        "window_days": days,
        "dataset": {"mode": mode, "last_ingest_at": meta.get("last_ingest_at")},
        "ads": ads,
        "search": search,
        "overdue_decisions": overdue,
        "pending_approvals": pending_approvals,
        "signals": signals,
    }
