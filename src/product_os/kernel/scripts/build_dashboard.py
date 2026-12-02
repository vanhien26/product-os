#!/usr/bin/env python3
"""
BUILD DASHBOARD - sinh dashboard.html self-contained cho Product OS.

Đọc trực tiếp (không cần server, không CDN, không API):
  - config.yaml                  : project profile, data sources, pipeline
  - 07_ANALYTICS/data/analytics.sqlite : funnel, search, commerce, decisions
  - 00_HARNESS_CORE/knowledge_registry.yaml + knowledge_freshness.json
  - packs/web-analytics/ga4_event_map.yaml : features + funnel steps
  - 08_DECISION_LOG/initiatives.json      : RICE ranking (nếu có)

Output: dashboard.html ở repo root - mở trực tiếp bằng browser.
Chạy lại script sau mỗi lần ingest/cập nhật để refresh số liệu.

Usage:
    ./.venv/bin/python scripts/build_dashboard.py
    ./.venv/bin/python scripts/build_dashboard.py --out bao-cao.html
"""

import argparse
import html
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

try:
    import yaml
except ImportError:
    print("[!] Thiếu pyyaml. Chạy ./setup.sh trước.")
    sys.exit(1)

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
CONFIG_PATH = REPO_ROOT / "config.yaml"
DB_PATH = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
KNOW_REGISTRY = REPO_ROOT / "00_HARNESS_CORE" / "knowledge_registry.yaml"
KNOW_FRESHNESS = REPO_ROOT / "00_HARNESS_CORE" / "knowledge_freshness.json"
EVENT_MAP = REPO_ROOT / "packs" / "web-analytics" / "ga4_event_map.yaml"
INITIATIVES = REPO_ROOT / "08_DECISION_LOG" / "initiatives.json"
DEFAULT_OUT = REPO_ROOT / "dashboard.html"
ACTION_QUEUE = REPO_ROOT / "reports" / "action_queue.json"
CWV_REPORT = REPO_ROOT / "reports" / "cwv.json"


def esc(v) -> str:
    return html.escape(str(v if v is not None else ""))


def fmt_num(n) -> str:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "-"
    if abs(n) >= 1_000_000:
        return f"{n/1_000_000:,.1f}M".replace(",", ".")
    if abs(n) >= 10_000:
        return f"{n/1_000:,.0f}K".replace(",", ".")
    return f"{n:,.0f}".replace(",", ".")


def fmt_money(n, currency="VND") -> str:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "-"
    if currency == "VND":
        return f"{n:,.0f}₫".replace(",", ".")
    return f"{n:,.0f} {currency}"


def load_yaml(path: Path):
    if not path.is_file():
        return None
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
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


def load_json(path: Path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


# ---------------------------------------------------------------- html render

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1c1f26;--mut:#6b7280;--line:#e5e7eb;
--acc:#0e7490;--acc2:#155e75;--good:#15803d;--warn:#b45309;--bad:#b91c1c;
--chip:#eef2f7}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;
background:var(--bg);color:var(--ink);line-height:1.5}
.wrap{max-width:1180px;margin:0 auto;padding:24px 20px 60px}
header.top{display:flex;flex-wrap:wrap;align-items:flex-end;gap:12px;
justify-content:space-between;margin-bottom:20px}
h1{font-size:22px;font-weight:700}
.sub{color:var(--mut);font-size:13px}
.badge{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12px;
font-weight:600}
.b-real{background:#dcfce7;color:var(--good)}
.b-sample{background:#fef3c7;color:var(--warn)}
.b-empty{background:#e5e7eb;color:var(--mut)}
.grid{display:grid;gap:14px}
.g2{grid-template-columns:repeat(auto-fit,minmax(300px,1fr))}
.g3{grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}
.g4{grid-template-columns:repeat(auto-fit,minmax(170px,1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;
padding:16px 18px}
.card h2{font-size:14px;font-weight:700;color:var(--mut);text-transform:uppercase;
letter-spacing:.04em;margin-bottom:10px}
.kpi{font-size:26px;font-weight:800}
.kpi small{font-size:12px;color:var(--mut);font-weight:500}
.bar{height:8px;border-radius:99px;background:var(--chip);overflow:hidden;margin-top:6px}
.bar>i{display:block;height:100%;background:var(--acc);border-radius:99px}
table{width:100%;border-collapse:collapse;font-size:13px}
th{text-align:left;color:var(--mut);font-weight:600;font-size:11px;
text-transform:uppercase;letter-spacing:.04em;padding:6px 8px;border-bottom:1px solid var(--line)}
td{padding:7px 8px;border-bottom:1px solid #f1f2f4;vertical-align:top}
tr:last-child td{border-bottom:none}
.pill{display:inline-block;padding:1px 8px;border-radius:99px;font-size:11px;font-weight:600}
.p-active{background:#dcfce7;color:var(--good)}
.p-testing{background:#fef3c7;color:var(--warn)}
.p-deprecated{background:#fee2e2;color:var(--bad)}
.p-in_progress{background:#dbeafe;color:#1d4ed8}
.p-done{background:#dcfce7;color:var(--good)}
.p-overdue{background:#fee2e2;color:var(--bad)}
.mut{color:var(--mut)} .right{text-align:right} .mono{font-family:ui-monospace,Menlo,monospace;font-size:12px}
.funnel-step{display:flex;align-items:center;gap:10px;margin:6px 0}
.funnel-step .lbl{width:120px;font-size:13px;color:var(--mut)}
.funnel-step .track{flex:1;height:26px;background:var(--chip);border-radius:6px;position:relative}
.funnel-step .fill{height:100%;border-radius:6px;background:var(--acc);min-width:2px}
.funnel-step .val{width:90px;text-align:right;font-weight:700;font-size:13px}
.cvr{font-size:12px;color:var(--mut);margin-left:130px}
.src{display:flex;justify-content:space-between;align-items:center;padding:8px 0;
border-bottom:1px solid #f1f2f4;font-size:13px}
.src:last-child{border-bottom:none}
.empty{color:var(--mut);font-size:13px;padding:14px 0;text-align:center}
.tag{background:var(--chip);border-radius:6px;padding:1px 7px;font-size:11px;color:var(--mut)}
footer{margin-top:28px;color:var(--mut);font-size:12px;text-align:center}
svg{display:block;width:100%;height:90px}
"""


def badge_for(mode: str) -> str:
    if mode == "real":
        return '<span class="badge b-real">Dữ liệu thật</span>'
    if mode == "sample":
        return '<span class="badge b-sample">Dữ liệu mẫu - không dùng kết luận</span>'
    return '<span class="badge b-empty">Chưa có dữ liệu</span>'


def render_header(cfg: dict, data: dict) -> str:
    proj = cfg.get("project") or {}
    metrics = cfg.get("metrics") or {}
    ns = metrics.get("north_star") or {}
    mode = (data["meta"] or {}).get("dataset_mode", "empty")

    ns_html = ""
    try:
        base = float(ns.get("current_baseline") or 0)
        tgt = float(ns.get("target_annual") or 0)
        if tgt > 0:
            pct = min(100, round(base / tgt * 100, 1)) if base else 0
            ns_html = f"""
            <div class="card" style="margin-top:14px">
              <h2>Mục tiêu năm - {esc(ns.get('name',''))}</h2>
              <div class="kpi">{fmt_num(base)} <small>/{fmt_num(tgt)} ({pct}%)</small></div>
              <div class="bar"><i style="width:{pct}%"></i></div>
            </div>"""
    except (TypeError, ValueError):
        pass

    return f"""
<header class="top">
  <div>
    <h1>{esc(proj.get('name','Chưa đặt tên'))}</h1>
    <div class="sub">{esc(proj.get('domain',''))} · Owner: {esc(proj.get('owner','-'))}
      · {esc(proj.get('description',''))}</div>
  </div>
  <div>{badge_for(mode)}</div>
</header>
{ns_html}"""


def render_sources(cfg: dict, data: dict) -> str:
    ds = (cfg.get("data_sources") or {})
    cards = []
    meta = data["meta"]
    last_ingest = meta.get("last_ingest_at", "-")

    from workflow import health
    health_map = {item["source"]: item for item in health(REPO_ROOT, DB_PATH)}

    def src_card(title, conf, detail, key):
        en = (conf or {}).get("enabled")
        item = health_map.get(key, {})
        state = item.get("state", "unknown")
        dot = "#15803d" if state == "ready" else "#b45309" if state in ("missing", "stale", "sample") else "#9ca3af"
        cards.append(f"""
        <div class="src">
          <span><span style="display:inline-block;width:8px;height:8px;border-radius:50%;
            background:{dot};margin-right:8px"></span><b>{esc(title)}</b>
            <div class="mut" style="font-size:12px">{esc(detail)}</div></span>
          <span class="tag">{esc(state)}</span>
        </div>""")

    ga4 = ds.get("ga4") or {}
    src_card("GA4 - Hành vi web", ga4,
             f"Property {ga4.get('property_id','-')} · {ga4.get('measurement_id','')} · "
             f"{ga4.get('currency','')} · ingest: {ga4.get('ingest_method','-')} · "
             f"data: {meta.get('ga4_dataset_mode', 'chưa xác nhận')} · "
             f"lần cuối: {meta.get('ga4_last_ingest_at', '-')} · {health_map['ga4']['reason']} · {health_map['ga4']['next']}", "ga4")
    gsc = ds.get("gsc") or {}
    src_card("GSC - Tìm kiếm", gsc,
             f"{gsc.get('site_url','-')} ({gsc.get('property_type','-')}) · "
             f"ingest: {gsc.get('ingest_method','-')} · "
             f"data: {meta.get('gsc_dataset_mode', 'chưa xác nhận')} · "
             f"lần cuối: {meta.get('gsc_last_ingest_at', '-')} · {health_map['gsc']['reason']} · {health_map['gsc']['next']}", "gsc")
    gtm = ds.get("gtm") or {}
    src_card("GTM - Event dictionary", gtm,
             f"Container {gtm.get('container_id','-')} · export: "
             f"{'có' if gtm.get('export_path') else 'chưa'}", "gtm")
    mcp = ds.get("mcp") or {}
    src_card("Backend/MCP", mcp,
             f"{mcp.get('backend_type','-')} · server: {mcp.get('server','-') or '-'}", "mcp")

    counts = data["counts"]
    return f"""
<div class="grid g2" style="margin-top:14px">
  <div class="card"><h2>Nguồn dữ liệu</h2>{''.join(cards)}
    <div class="mut" style="font-size:12px;margin-top:8px">
      Ingest gần nhất: {esc(last_ingest)}</div></div>
  <div class="card"><h2>Data mart</h2>
    <table>
      <tr><th>Bảng</th><th class="right">Số dòng</th></tr>
      <tr><td>Tính năng (dim_features)</td><td class="right">{fmt_num(counts.get('dim_features'))}</td></tr>
      <tr><td>Funnel hàng ngày</td><td class="right">{fmt_num(counts.get('fact_funnel_daily'))}</td></tr>
      <tr><td>Search hàng ngày (GSC)</td><td class="right">{fmt_num(counts.get('fact_search_daily'))}</td></tr>
      <tr><td>AI citation (dòng theo nguồn và kỳ)</td><td class="right">{fmt_num(counts.get('fact_ai_citations'))}</td></tr>
      <tr><td>Commerce hàng ngày (backend)</td><td class="right">{fmt_num(counts.get('fact_commerce_daily'))}</td></tr>
      <tr><td>Từ khóa mục tiêu</td><td class="right">{fmt_num(counts.get('dim_search_demand'))}</td></tr>
      <tr><td>Quyết định cần đối soát</td><td class="right">{fmt_num(counts.get('decision_audit_trail'))}</td></tr>
    </table>
  </div>
</div>"""


def render_action_queue(cfg: dict, data: dict) -> str:
    queue = data.get("action_queue") or {}
    items = queue.get("items") or []
    if not items:
        return '<div class="card"><div class="empty">Chưa có hàng đợi. Chạy product-os actions sau khi scan.</div></div>'
    rows = "".join(
        f"<tr><td>{esc(item.get('code'))}<div class='mut'>{esc(item.get('url'))}</div></td>"
        f"<td>{esc(item.get('severity'))}</td><td>{esc(item.get('evidence'))}</td>"
        f"<td>{esc(item.get('status'))}</td></tr>" for item in items[:20])
    return (f'<div class="card"><div class="mut">{esc(queue.get("scope"))}</div><table>'
            '<tr><th>Phát hiện</th><th>Mức</th><th>Bằng chứng</th><th>Trạng thái</th></tr>'
            f'{rows}</table></div>')


def render_funnel(cfg: dict, data: dict) -> str:
    funnel = data.get("funnel") or {}
    steps = funnel.get("steps") or [0, 0, 0, 0]
    labels = []
    stages = ((cfg.get("funnel_stages") or {}))
    for k in ("stage_1", "stage_2", "stage_3", "stage_4"):
        labels.append((stages.get(k) or {}).get("name") or k)
    base = steps[0] or 0
    cur = base
    rows = []
    for i, (lbl, val) in enumerate(zip(labels, steps)):
        pct = round(val / base * 100, 1) if base else 0
        width = round(val / max(steps) * 100, 1) if max(steps) else 0
        cvr = ""
        if i > 0 and cur:
            cvr = f'<div class="cvr">CVR từ bước trước: {val/cur*100:.1f}%</div>'
        cur = val if val else cur
        rows.append(f"""
        <div class="funnel-step">
          <div class="lbl">{esc(lbl)}</div>
          <div class="track"><div class="fill" style="width:{width}%"></div></div>
          <div class="val">{fmt_num(val)} <small class="mut">({pct}%)</small></div>
        </div>{cvr}""")

    # per-feature table
    feats = funnel.get("features") or []
    feat_rows = ""
    if feats:
        feat_rows = "<table><tr><th>Tính năng</th><th>Nhóm</th><th class='right'>Truy cập</th>" \
                    "<th class='right'>Chuyển đổi</th><th class='right'>Doanh thu</th></tr>"
        currency = ((cfg.get("data_sources") or {}).get("ga4") or {}).get("currency", "VND")
        for f in feats:
            feat_rows += (f"<tr><td>{esc(f.get('feature_name'))}</td>"
                          f"<td><span class='tag'>{esc(f.get('category'))}</span></td>"
                          f"<td class='right'>{fmt_num(f.get('v1'))}</td>"
                          f"<td class='right'>{fmt_num(f.get('v3'))}</td>"
                          f"<td class='right'>{fmt_money(f.get('rev'), currency)}</td></tr>")
        feat_rows += "</table>"
    else:
        feat_rows = '<div class="empty">Chưa có dữ liệu funnel - chạy ingest GA4 trước.</div>'

    return f"""
<div class="grid g2" style="margin-top:14px">
  <div class="card"><h2>Phễu chuyển đổi (toàn bộ)</h2>{''.join(rows)}
    <div class="mut" style="font-size:12px;margin-top:8px">
      Doanh thu ghi nhận: {fmt_money(funnel.get('revenue'), ((cfg.get('data_sources') or {}).get('ga4') or {}).get('currency','VND'))}</div></div>
  <div class="card"><h2>Theo tính năng</h2>{feat_rows}</div>
</div>"""


def render_search(cfg: dict, data: dict) -> str:
    s = data.get("search") or {}
    top = s.get("top") or []
    rows = ""
    if top:
        rows = "<table><tr><th>Từ khóa</th><th class='right'>Clicks</th>" \
               "<th class='right'>Impressions</th></tr>"
        for t in top:
            rows += (f"<tr><td class='mono'>{esc(t.get('keyword'))}</td>"
                     f"<td class='right'>{fmt_num(t.get('c'))}</td>"
                     f"<td class='right'>{fmt_num(t.get('i'))}</td></tr>")
        rows += "</table>"
    else:
        rows = '<div class="empty">Chưa có dữ liệu GSC - chạy ingest_gsc trước.</div>'
    pos = s.get("position")
    return f"""
<div class="grid g2" style="margin-top:14px">
  <div class="card"><h2>Organic Search (GSC)</h2>
    <div class="grid g3">
      <div><div class="kpi">{fmt_num(s.get('clicks'))}</div><div class="mut">Clicks</div></div>
      <div><div class="kpi">{fmt_num(s.get('impressions'))}</div><div class="mut">Impressions</div></div>
      <div><div class="kpi">{f"{s['ctr']:.1f}%" if s.get('ctr') is not None else '-'}</div>
        <div class="mut">CTR TB · hạng TB {f"{pos:.1f}" if pos else '-'}</div></div>
    </div></div>
  <div class="card"><h2>Từ khóa top theo impressions</h2>{rows}</div>
</div>"""


def render_commerce(cfg: dict, data: dict) -> str:
    c = data.get("commerce") or {}
    src_rows = ""
    for s in c.get("by_source") or []:
        src_rows += (f"<tr><td>{esc(s.get('source'))}</td>"
                     f"<td class='right'>{fmt_num(s.get('o'))}</td>"
                     f"<td class='right'>{fmt_money(s.get('r'), s.get('cur') or c.get('currency'))}</td></tr>")
    body = src_rows or '<tr><td colspan="3" class="empty">Chưa có dữ liệu backend (MCP).</td></tr>'
    recon = ""
    funnel_rev = (data.get("funnel") or {}).get("revenue") or 0
    if c.get("revenue") and funnel_rev:
        diff = c["revenue"] - funnel_rev
        pct = diff / c["revenue"] * 100 if c["revenue"] else 0
        recon = (f'<div class="mut" style="font-size:12px;margin-top:8px">Đối soát: backend '
                 f'{fmt_money(c["revenue"], c.get("currency"))} vs GA4 '
                 f'{fmt_money(funnel_rev)} → chênh {pct:+.1f}% '
                 f'({"GA4 đo thiếu" if diff > 0 else "GA4 đo dư" if diff < 0 else "khớp"})</div>')
    return f"""
<div class="card" style="margin-top:14px"><h2>Doanh thu thật từ backend (đối soát GA4)</h2>
  <div class="grid g3">
    <div><div class="kpi">{fmt_num(c.get('orders'))}</div><div class="mut">Đơn hàng</div></div>
    <div><div class="kpi">{fmt_money(c.get('revenue'), c.get('currency'))}</div><div class="mut">Doanh thu backend</div></div>
    <div><div class="kpi">{fmt_num(len(c.get('by_source') or []))}</div><div class="mut">Nguồn backend</div></div>
  </div>
  <table style="margin-top:10px"><tr><th>Nguồn</th><th class="right">Đơn</th><th class="right">Doanh thu</th></tr>{body}</table>
  {recon}</div>"""


def render_knowledge(cfg: dict, data: dict) -> str:
    k = data.get("knowledge") or {}
    summ = k.get("summary") or {}
    entries = k.get("entries") or []

    # freshness chips
    chips = ""
    for key, label in (("fresh_count", "Mới"), ("stale_count", "Cũ"),
                       ("normative_count", "Chuẩn hóa"), ("unknown_count", "Chưa rõ")):
        chips += f'<span class="tag" style="margin-right:6px">{label}: {summ.get(key,0)}</span>'

    # group entries by domain
    by_domain = {}
    for e in entries:
        by_domain.setdefault(e.get("domain", "khac"), []).append(e)

    domain_rows = ""
    for dom, ents in sorted(by_domain.items()):
        status_counts = {}
        for e in ents:
            st = e.get("status", "active")
            status_counts[st] = status_counts.get(st, 0) + 1
        st_txt = " · ".join(f"{s}:{n}" for s, n in status_counts.items())
        domain_rows += (f"<tr><td><b>{esc(dom)}</b></td><td class='right'>{len(ents)}</td>"
                        f"<td class='mut'>{esc(st_txt)}</td></tr>")

    table = (f"<table><tr><th>Nhóm tri thức</th><th class='right'>Số nguồn</th>"
             f"<th>Trạng thái</th></tr>{domain_rows}</table>"
             if domain_rows else '<div class="empty">Chưa đăng ký nguồn tri thức.</div>')

    return f"""
<div class="grid g2" style="margin-top:14px">
  <div class="card"><h2>Sức khỏe tri thức</h2>
    <div style="margin-bottom:8px">{chips}</div>
    <div class="mut" style="font-size:12px">Tổng nguồn đã đăng ký:
      {summ.get('total_sources_checked','-')} · kiểm tra lần cuối:{' '}
      {esc((data.get('knowledge') or {}).get('freshness_generated','-'))}</div>
  </div>
  <div class="card"><h2>Kho tri thức theo nhóm</h2>{table}</div>
</div>"""


def render_decisions(cfg: dict, data: dict) -> str:
    decs = data.get("decisions") or []
    if not decs:
        return f"""
<div class="card" style="margin-top:14px"><h2>Quyết định & đối soát</h2>
<div class="empty">Chưa có quyết định nào được log - dùng track_decisions.py để ghi nhận.</div></div>"""
    today = datetime.now().date().isoformat()
    rows = ""
    for d in decs:
        status = d.get("status", "")
        due = d.get("review_date", "")
        cls = "p-overdue" if status.upper() == "IN_PROGRESS" and due and due < today else \
              ("p-in_progress" if status.upper() == "IN_PROGRESS" else "p-done")
        actual = d.get("actual_val")
        prog = ""
        if actual is not None and d.get("baseline_val") is not None and d.get("target_val") is not None:
            try:
                b, t, a = float(d["baseline_val"]), float(d["target_val"]), float(actual)
                pct = round((a - b) / (t - b) * 100, 0) if t != b else 0
                prog = f'<div class="bar" style="width:120px;display:inline-block;vertical-align:middle"><i style="width:{max(0,min(100,pct))}%"></i></div> <span class="mut">{pct:.0f}%</span>'
            except (TypeError, ValueError):
                pass
        rows += (f"<tr><td>{esc(d.get('decision_name'))}<div class='mut' style='font-size:11px'>"
                 f"{esc(d.get('metric_name'))}</div></td>"
                 f"<td><span class='pill {cls}'>{esc(status)}</span></td>"
                 f"<td class='mono'>{esc(due)}</td>"
                 f"<td class='right'>{prog or '-'}"
                 f"{'<div class=mut style=font-size:11px>' + fmt_num(actual) + '</div>' if actual is not None else ''}</td></tr>")
    return f"""
<div class="card" style="margin-top:14px"><h2>Quyết định & đối soát (closed-loop)</h2>
<table><tr><th>Quyết định</th><th>Trạng thái</th><th>Hạn review</th><th class="right">Tiến độ</th></tr>{rows}</table></div>"""


def render_initiatives(cfg: dict, data: dict) -> str:
    inits = data.get("initiatives") or []
    if not inits:
        return f"""
<div class="card" style="margin-top:14px"><h2>Sáng kiến (RICE)</h2>
<div class="empty">Chưa có initiatives.json - copy từ initiatives.example.json rồi chạy prioritize_initiatives.py.</div></div>"""
    rows = "<table><tr><th>Sáng kiến</th><th class='right'>RICE</th>"
    rows += "<th class='right'>Reach</th><th class='right'>Impact</th><th class='right'>Conf.%</th><th class='right'>Effort(w)</th></tr>"
    for it in inits[:15]:
        rows += (f"<tr><td>{esc(it.get('name'))}</td>"
                 f"<td class='right'><b>{it.get('rice') if it.get('rice') is not None else '-'}</b></td>"
                 f"<td class='right'>{fmt_num(it.get('reach'))}</td>"
                 f"<td class='right'>{it.get('impact','-')}</td>"
                 f"<td class='right'>{it.get('confidence','-')}</td>"
                 f"<td class='right'>{it.get('effort_weeks','-')}</td></tr>")
    rows += "</table>"
    return f"""
<div class="card" style="margin-top:14px"><h2>Sáng kiến ưu tiên (RICE)</h2>{rows}</div>"""


def render_event_map(cfg: dict, data: dict) -> str:
    em = data.get("event_map") or {}
    feats = em.get("features") or []
    steps = ["visits", "engagements", "conversions", "value_events"]
    if not feats:
        return f"""
<div class="card" style="margin-top:14px"><h2>Event map GA4</h2>
<div class="empty">Chưa có ga4_event_map.yaml - chạy init_project.py hoặc ingest_gtm_export.py.</div></div>"""
    rows = "<table><tr><th>Tính năng</th>" + "".join(f"<th>{s}</th>" for s in steps) + "</tr>"
    for f in feats:
        cells = ""
        st = f.get("steps") or {}
        for s in steps:
            spec = st.get(s)
            if isinstance(spec, dict):
                kind = spec.get("kind", "?")
                val = spec.get("value", "")
                cells += f"<td class='mono' style='font-size:11px'>{esc(kind)}:{esc(val)}</td>"
            else:
                cells += "<td class='mut'>-</td>"
        rows += (f"<tr><td>{esc(f.get('feature_name') or f.get('feature_id'))}"
                 f"<div class='mut' style='font-size:11px'>{esc(f.get('feature_id'))}</div></td>{cells}</tr>")
    rows += "</table>"
    rev = em.get("revenue_metric")
    return f"""
<div class="card" style="margin-top:14px"><h2>Event map GA4 → funnel</h2>
<div class="mut" style="font-size:12px;margin-bottom:8px">Revenue metric: {esc(rev or '-')}</div>{rows}</div>"""


def render_tech_health(cfg: dict, data: dict) -> str:
    idx = data.get("index_coverage") or {}
    total_idx = idx.get("total", 0)
    passed_idx = idx.get("passed", 0)
    issues_idx = idx.get("issues") or []
    if total_idx == 0:
        idx_body = '<div class="empty">Chưa có dữ liệu Index. Chạy: product-os ingest gsc-inspect --from-gsc --top 50</div>'
    else:
        fail_cnt = total_idx - passed_idx
        rows_html = "".join(
            f"<tr><td title='{esc(r.get('url'))}'>{esc((r.get('url') or '')[-48:])}</td>"
            f"<td>{esc(r.get('verdict') or '-')}</td>"
            f"<td>{esc(r.get('coverage_state') or '-')}</td></tr>"
            for r in issues_idx[:10]
        )
        tbl = (f"<table><tr><th>URL</th><th>Verdict</th><th>Trạng thái</th></tr>{rows_html}</table>"
               if issues_idx else '<div class="sub" style="margin-top:8px">Tất cả URL đã kiểm tra đều PASS.</div>')
        idx_body = (f"<div class='kpi'>{passed_idx}/{total_idx} <small>URL đạt PASS ({fail_cnt} cần chú ý)</small></div>"
                    + tbl)

    cwv = data.get("cwv") or {}
    cwv_results = cwv.get("results") or []
    if not cwv_results:
        cwv_body = '<div class="empty">Chưa có dữ liệu CWV. Chạy: product-os cwv --from-scan</div>'
    else:
        rows_cwv = []
        for r in cwv_results[:10]:
            url = (r.get("url") or "")[-40:]
            strat = r.get("strategy") or "-"
            if not r.get("ok"):
                rows_cwv.append(f"<tr><td>{esc(url)}</td><td>{esc(strat)}</td><td colspan='4'>ERROR</td></tr>")
                continue
            perf = (r.get("scores") or {}).get("performance", "-")
            lab = r.get("lab") or {}
            field = r.get("field") or {}

            def _metric_txt(k):
                if k in field and field[k].get("value") is not None:
                    return f"{field[k]['value']} (field)"
                if k in lab and lab[k].get("display"):
                    return f"{lab[k]['display']} (lab)"
                return "-"

            rows_cwv.append(
                f"<tr><td title='{esc(r.get('url'))}'>{esc(url)}</td>"
                f"<td>{esc(strat)}</td><td class='right'>{esc(perf)}</td>"
                f"<td class='right'>{esc(_metric_txt('lcp'))}</td>"
                f"<td class='right'>{esc(_metric_txt('inp'))}</td>"
                f"<td class='right'>{esc(_metric_txt('cls'))}</td></tr>"
            )
        gen = (cwv.get("generated_at") or "-")[:19]
        cwv_body = (
            f"<div class='sub'>Cập nhật: {esc(gen)}</div>"
            f"<table><tr><th>URL</th><th>Thiết bị</th><th class='right'>Perf</th>"
            f"<th class='right'>LCP</th><th class='right'>INP</th><th class='right'>CLS</th></tr>"
            + "".join(rows_cwv) + "</table>"
        )

    return f"""
<div class="grid g2" style="margin-top:14px">
  <div class="card"><h2>Index Coverage (GSC Inspect)</h2>{idx_body}</div>
  <div class="card"><h2>Core Web Vitals (PSI)</h2>{cwv_body}</div>
</div>"""


def render_pipeline(cfg: dict, data: dict) -> str:
    ing = cfg.get("ingest") or {}
    items = [
        ("GA4 backfill", f"{ing.get('ga4_backfill_days','-')} ngày"),
        ("GSC backfill", f"{ing.get('gsc_backfill_days','-')} ngày"),
        ("Nhịp ingest", ing.get("cadence", "-")),
        ("Nhịp báo cáo", ing.get("report_cadence", "-")),
    ]
    body = "".join(f"<tr><td>{esc(k)}</td><td class='right'>{esc(v)}</td></tr>" for k, v in items)
    return f"""
<div class="card" style="margin-top:14px"><h2>Pipeline</h2>
<table>{body}</table></div>"""


SECTION_TITLES = [
    ("Nguồn dữ liệu & Data mart", render_sources),
    ("Hàng đợi từ scan", render_action_queue),
    ("Phễu chuyển đổi", render_funnel),
    ("Organic Search", render_search),
    ("Tình trạng Index & CWV", render_tech_health),
    ("Doanh thu backend", render_commerce),
    ("Tri thức", render_knowledge),
    ("Quyết định", render_decisions),
    ("Sáng kiến", render_initiatives),
    ("Event map", render_event_map),
    ("Pipeline", render_pipeline),
]


def build(cfg: dict, data: dict) -> str:
    body = render_header(cfg, data)
    for title, fn in SECTION_TITLES:
        try:
            body += f'<h2 style="font-size:16px;margin:22px 0 4px">{title}</h2>' + fn(cfg, data)
        except Exception as e:  # dashboard không được sập vì 1 section
            body += (f'<div class="card" style="margin-top:14px"><h2>{esc(title)}</h2>'
                     f'<div class="empty">Lỗi render: {esc(e)}</div></div>')
    return f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Product OS - {esc((cfg.get('project') or {}).get('name','Dashboard'))}</title>
<style>{CSS}</style></head><body><div class="wrap">
{body}
<footer>Generated {esc(datetime.now().isoformat(timespec='seconds'))} · 
Product OS dashboard · Chạy lại scripts/build_dashboard.py để cập nhật</footer>
</div></body></html>"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Build static Product OS dashboard")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="Đường dẫn file HTML đầu ra")
    args = parser.parse_args()

    cfg = load_yaml(CONFIG_PATH) or {}
    data = collect(cfg, DB_PATH)

    # knowledge freshness generated_at cho hiển thị
    fresh = load_json(KNOW_FRESHNESS) or {}
    data["knowledge"]["freshness_generated"] = fresh.get("generated_at", "-")

    html_out = build(cfg, data)
    out = Path(args.out)
    out.write_text(html_out, encoding="utf-8")
    print(f"[+] Dashboard: {out} ({len(html_out)//1024} KB)")
    print("    -> Mở bằng browser: file://" + str(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
