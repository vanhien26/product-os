"""Product OS - MCP server (stdio).

Expose data mart + decision log + knowledge như MCP tools để mọi agent
(Devin, Claude, Cursor...) truy vấn trực tiếp trong session làm việc.

Chạy: product-os mcp   (workspace resolve như CLI: --root/PID env/./product-os/.)

Tools:
  product_os_status      - project profile + dataset health tổng quan
  check_dataset          - dataset_mode, độ mới, số dòng từng bảng
  query_funnel           - funnel metrics theo feature hoặc toàn bộ
  query_funnel_summary   - tổng hợp visits -> engagements -> conversions + CVR
  query_search           - top keywords GSC
  query_commerce         - doanh thu backend theo source
  query_ads              - chi tiêu Ads (Meta/Google) + đối soát Blended ROAS
  check_ads_action_guard - chốt chặn trước hành động Ads (Meta/Google) qua MCP
  list_decisions         - decision audit trail
  log_decision           - ghi quyết định mới vào decision_audit_trail
  get_project_profile    - config non-secret (project, funnel, sources)
  search_knowledge       - tìm trong các file knowledge đã đăng ký
  query_index_coverage   - index coverage mới nhất từ GSC URL Inspection
  get_web_health_summary - tóm tắt web scan và Core Web Vitals
  get_session_context    - context khởi động gọn, gồm preflight
  agent_preflight        - các cổng chặn trước khi phân tích hoặc gọi LLM
  audit_seo              - lệnh audit-seo: brief technical + index + CWV
  check_funnel           - lệnh check-funnel: funnel summary + điểm rớt CVR
  draft_prd              - lệnh draft-prd: trả PRD template + hướng dẫn
  find_seo_cannibalization - keyword có >=2 URL cùng nhận traffic (GSC)
  find_striking_distance - keyword hạng 4-20 CTR thấp (quick win SEO)
  find_content_decay     - URL tụt clicks/position 2 kỳ 28 ngày (Content Refresh)
  generate_content_brief - dàn ý bài viết từ GSC keywords + memory insights
"""

import functools
import json
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

try:
    import yaml
except ImportError:
    print("[!] Thiếu pyyaml - cài package product-os đúng cách.", file=sys.stderr)
    sys.exit(1)

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:
    print("[!] Thiếu package 'mcp'. Cài: pip install 'mcp>=1.10'", file=sys.stderr)
    sys.exit(1)

from .workspace import KERNEL_ROOT, find_workspace

INSTRUCTIONS = (
    "Product OS là AI Product Manager agent cho dự án web. "
    "Dùng các tool product_os_* để đọc funnel GA4, search GSC, commerce backend, "
    "dataset health, decision log và knowledge base của workspace hiện tại. "
    "Luôn check_dataset trước khi kết luận số liệu; dataset_mode='sample' "
    "nghĩa là dữ liệu giả lập, cấm dùng cho quyết định kinh doanh. "
    "Gọi agent_preflight trước khi phân tích; nếu analysis_allowed=false thì dừng."
)

mcp = FastMCP("Product OS", instructions=INSTRUCTIONS)


def _ws() -> Path:
    ws = find_workspace(os.environ.get("PRODUCT_OS_ROOT", ""))
    if not ws:
        raise RuntimeError(
            "Không tìm thấy Product OS workspace "
            "(cần config.yaml + 07_ANALYTICS). Set PRODUCT_OS_ROOT.")
    return ws


def _db() -> sqlite3.Connection:
    db = _ws() / "07_ANALYTICS" / "data" / "analytics.sqlite"
    if not db.is_file():
        raise RuntimeError(f"Chưa có data mart: {db}. Chạy product-os setup trước.")
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _meta(conn) -> dict:
    try:
        return {r["key"]: r["value"] for r in
                conn.execute("SELECT key, value FROM meta")}
    except sqlite3.Error:
        return {}


def _cfg() -> dict:
    p = _ws() / "config.yaml"
    if not p.is_file():
        return {}
    try:
        return yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _require_write_approval(fn):
    """Chặn MCP write tool (registry requires_approval=true) cho tới khi có
    approval APPROVED khớp fingerprint args trong agent_approvals.

    Flow: tool trả denial kèm approval_request -> agent gọi
    agent_request_approval(action, detail=approval_request.detail) -> human
    approve qua agent_resolve_approval -> agent retry tool với cùng args.
    """
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        from .agent_runtime import gated_write_check
        denial = gated_write_check(_ledger_db(), fn.__name__, args, kwargs, func=fn)
        if denial is not None:
            return denial
        return fn(*args, **kwargs)
    return wrapper


@mcp.tool()
def product_os_status() -> dict:
    """Tổng quan nhanh: project, dataset mode, số dòng các bảng, ingest gần nhất."""
    ws = _ws()
    conn = _db()
    meta = _meta(conn)
    counts = {}
    for t in ("dim_features", "fact_funnel_daily", "fact_search_daily",
              "fact_ai_citations", "fact_commerce_daily", "fact_ads_daily",
              "dim_search_demand", "decision_audit_trail"):
        try:
            counts[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        except sqlite3.Error:
            counts[t] = None
    conn.close()
    cfg = _cfg()
    proj = cfg.get("project") or {}
    if not isinstance(proj, dict):
        proj = {"name": str(proj)}
    return {
        "workspace": str(ws),
        "project": proj.get("name"),
        "domain": proj.get("domain"),
        "dataset_mode": meta.get("dataset_mode", "unknown"),
        "source_modes": {source: meta.get(f"{source}_dataset_mode", "unknown")
                         for source in ("ga4", "gsc")},
        "last_ingest_at": meta.get("last_ingest_at"),
        "table_counts": counts,
    }


@mcp.tool()
def check_dataset() -> dict:
    """Sức khỏe dataset: mode (empty/sample/real), độ mới ingest, cảnh báo."""
    conn = _db()
    meta = _meta(conn)
    conn.close()
    mode = meta.get("dataset_mode", "empty")
    last = meta.get("last_ingest_at")
    warnings = []
    if mode == "sample":
        warnings.append("DATASET_MODE=SAMPLE: số liệu là random, CẤM dùng kết luận kinh doanh")
    if mode == "empty":
        warnings.append("Chưa có dữ liệu - cần ingest qua product-os ingest")
    if mode == "real":
        for source in ("ga4", "gsc"):
            if meta.get(f"{source}_dataset_mode") != "real":
                warnings.append(f"{source.upper()} chưa được xác nhận ingest dữ liệu thật")
    if last:
        try:
            ts = datetime.fromisoformat(last)
            age = (datetime.now() - ts).days
            if age > 2:
                warnings.append(f"last_ingest_at cách đây {age} ngày - dữ liệu có thể stale")
        except ValueError:
            pass
    return {"dataset_mode": mode, "last_ingest_at": last,
            "source_modes": {source: meta.get(f"{source}_dataset_mode", "unknown")
                             for source in ("ga4", "gsc")},
            "warnings": warnings, "meta": meta}


@mcp.tool()
def query_funnel(feature_id: str = "", days: int = 0) -> list:
    """Số liệu funnel theo ngày. feature_id để trống = tất cả features.
    days>0 giới hạn N ngày gần nhất."""
    conn = _db()
    sql = """SELECT d.date, f.feature_name, f.category,
                    d.step_1_visits, d.step_2_engagements,
                    d.step_3_conversions, d.step_4_value_events, d.revenue_vnd
             FROM fact_funnel_daily d
             JOIN dim_features f ON f.feature_id = d.feature_id
             WHERE 1=1"""
    params = []
    if feature_id:
        sql += " AND d.feature_id = ?"
        params.append(feature_id)
    if days and days > 0:
        sql += " AND d.date >= date('now', ?)"
        params.append(f"-{days} days")
    sql += " ORDER BY d.date DESC, f.feature_name LIMIT 500"
    rows = [dict(r) for r in conn.execute(sql, params)]
    conn.close()
    return rows


@mcp.tool()
def query_funnel_summary() -> list:
    """Tổng hợp funnel per feature: visits -> engagements -> conversions -> value + CVR."""
    conn = _db()
    rows = [dict(r) for r in conn.execute("""
        SELECT f.feature_id, f.feature_name, f.category, f.zone,
               SUM(d.step_1_visits) visits, SUM(d.step_2_engagements) engagements,
               SUM(d.step_3_conversions) conversions,
               SUM(d.step_4_value_events) value_events,
               SUM(d.revenue_vnd) revenue
        FROM dim_features f LEFT JOIN fact_funnel_daily d
          ON f.feature_id = d.feature_id
        GROUP BY f.feature_id ORDER BY visits DESC""")]
    conn.close()
    for r in rows:
        v = r.get("visits") or 0
        r["engagement_cvr_pct"] = round((r.get("engagements") or 0) / v * 100, 2) if v else None
        r["conversion_cvr_pct"] = round((r.get("conversions") or 0) / v * 100, 2) if v else None
    return rows


@mcp.tool()
def query_search(limit: int = 20) -> list:
    """Top keywords GSC theo impressions: clicks, impressions, ctr, position TB."""
    conn = _db()
    rows = [dict(r) for r in conn.execute("""
        SELECT keyword, SUM(clicks) clicks, SUM(impressions) impressions,
               100.0 * SUM(clicks) / NULLIF(SUM(impressions), 0) ctr,
               SUM(position * impressions) / NULLIF(SUM(impressions), 0) avg_position
        FROM fact_search_daily GROUP BY keyword
        ORDER BY impressions DESC LIMIT ?""", (limit,))]
    conn.close()
    return rows


@mcp.tool()
def query_commerce() -> list:
    """Doanh thu backend theo source (woocommerce/haravan/sapo...) - nguồn truth đối soát GA4."""
    conn = _db()
    rows = [dict(r) for r in conn.execute("""
        SELECT source, SUM(orders) orders, SUM(revenue) revenue,
               MAX(currency) currency, SUM(raw_count) raw_records
        FROM fact_commerce_daily GROUP BY source""")]
    conn.close()
    return rows


@mcp.tool()
def query_ads(limit: int = 20) -> dict:
    """Chi tiêu Ads (Meta + Google, tách theo source) theo campaign và đối soát
    Blended ROAS với backend (gộp mọi nền tảng)."""
    conn = _db()
    campaigns = [dict(r) for r in conn.execute("""
        SELECT source, campaign_name,
               SUM(spend) AS spend,
               SUM(impressions) AS impressions,
               SUM(clicks) AS clicks,
               SUM(conversions) AS reported_conversions,
               SUM(reported_revenue) AS reported_revenue,
               ROUND(SUM(reported_revenue) / NULLIF(SUM(spend), 0), 2) AS platform_roas
        FROM fact_ads_daily
        GROUP BY source, campaign_name
        ORDER BY spend DESC
        LIMIT ?""", (limit,))]
    try:
        blended = [dict(r) for r in conn.execute("""
            SELECT date, ad_spend, ads_reported_revenue, backend_revenue,
                   ga4_revenue, platform_roas, blended_roas
            FROM v_ads_blended_roas
            ORDER BY date DESC
            LIMIT ?""", (limit,))]
    except sqlite3.Error:
        blended = []
    conn.close()
    return {"campaigns": campaigns, "blended_daily": blended}


@mcp.tool()
def check_ads_action_guard(
    action: str,
    target_id: str = "",
    budget_change_pct: float = 0.0,
    target_status: str = "PAUSED",
    approved_by_user: bool = False,
    platform: str = "meta_ads",
    landing_url: str = "",
) -> dict:
    """Chốt chặn an toàn bắt buộc trước khi thực thi hành động Ads (Meta/Google)
    qua MCP. platform: 'meta_ads' | 'google_ads'. Có kiểm tra sức khỏe landing_url."""
    ws = _ws()
    for lib_dir in (ws / "scripts" / "lib", Path(__file__).resolve().parents[2] / "scripts" / "lib"):
        if lib_dir.is_dir() and str(lib_dir) not in sys.path:
            sys.path.insert(0, str(lib_dir))
    from mcp_guard import check_ads_action

    pct = budget_change_pct if action == "update_budget" else None
    return check_ads_action(
        ws=ws,
        action=action,
        target_id=target_id,
        budget_change_pct=pct,
        target_status=target_status,
        approved_by_user=approved_by_user,
        platform=platform,
        landing_url=landing_url,
    )


@mcp.tool()
def analyze_paid_organic_overlap(top_rank_threshold: float = 3.0, limit: int = 20,
                                 days: int = 28) -> dict:
    """Paid-Organic Overlap Signal: đối chiếu từ khóa Top Organic (GSC) với
    chiến dịch Ads có chi tiêu trong `days` ngày gần nhất.
    Tín hiệu giao thoa để review thủ công - không phải incremental ads value
    và không đủ cơ sở kết luận cannibalization."""
    conn = _db()
    from .ads_seo import analyze_paid_organic_overlap as _analyze
    res = _analyze(conn, top_rank_threshold=top_rank_threshold, limit=limit, days=days)
    conn.close()
    return res


@mcp.tool()
def check_search_updates(days: int = 30) -> dict:
    """Lấy danh sách Google Core/Spam/Ranking updates gần đây từ Google Search Status Dashboard
    để đối chiếu trước khi kết luận nguyên nhân tụt traffic GSC."""
    from .ads_seo import fetch_google_search_updates
    return fetch_google_search_updates(days=days)


@mcp.tool()
def find_seo_cannibalization(days: int = 28, min_impressions: int = 10,
                             limit: int = 50) -> dict:
    """Keyword có >=2 URL cùng nhận impressions/clicks (GSC cannibalization).
    Cần gộp intent, canonical hoặc 301 về 1 URL đích."""
    conn = _db()
    from .gsc_growth import find_seo_cannibalization as _find
    res = _find(conn, days=days, min_impressions=min_impressions, limit=limit)
    conn.close()
    return res


@mcp.tool()
def find_striking_distance(days: int = 28, min_position: float = 4.0,
                           max_position: float = 20.0, min_impressions: int = 100,
                           max_ctr_pct: float = 0.0, limit: int = 50) -> dict:
    """Keyword hạng 4-20, impressions cao nhưng CTR thấp hơn kỳ vọng vị trí.
    Quick win SEO: sửa title/meta + internal link trước khi viết content mới.
    max_ctr_pct=0 nghĩa là chỉ dùng benchmark CTR theo vị trí."""
    conn = _db()
    from .gsc_growth import find_striking_distance as _find
    res = _find(
        conn, days=days, min_position=min_position, max_position=max_position,
        min_impressions=min_impressions,
        max_ctr_pct=max_ctr_pct if max_ctr_pct > 0 else None, limit=limit,
    )
    conn.close()
    return res


@mcp.tool()
def find_content_decay(window_days: int = 28, min_clicks_drop_pct: float = 30.0,
                       limit: int = 50) -> dict:
    """URL tụt clicks/position giữa 2 kỳ 28 ngày -> ưu tiên Content Refresh.
    demand_collapse_suspected=true nghĩa là impressions sập - check
    check_search_updates trước khi kết luận do content."""
    conn = _db()
    from .gsc_growth import find_content_decay as _find
    res = _find(conn, window_days=window_days,
                min_clicks_drop_pct=min_clicks_drop_pct, limit=limit)
    conn.close()
    return res


@mcp.tool()
def generate_content_brief(topic: str, feature_key: str = "", days: int = 28) -> dict:
    """Dàn ý bài viết bám sát câu hỏi tìm kiếm thật (GSC) + nỗi đau khách hàng
    trong Hybrid Memory. Truyền feature_key để lọc insight theo feature."""
    conn = _db()
    from .gsc_growth import generate_content_brief as _brief
    res = _brief(conn, topic=topic, feature_key=feature_key, days=days)
    conn.close()
    return res


@mcp.tool()
def list_decisions(status: str = "") -> list:
    """Decision audit trail. status: IN_PROGRESS | ACHIEVED | MISSED | '' = tất cả.
    Quá hạn review_date vẫn là IN_PROGRESS - chạy track_decisions.py --audit để đối soát."""
    conn = _db()
    sql = """SELECT id, logged_at, domain, decision_name, metric_name,
                    metric_direction, metric_sql, baseline_val, target_val,
                    actual_val, review_date, status, notes
             FROM decision_audit_trail"""
    params = []
    if status:
        sql += " WHERE status = ?"
        params.append(status.upper())
    sql += " ORDER BY review_date"
    rows = [dict(r) for r in conn.execute(sql, params)]
    conn.close()
    return rows


@mcp.tool()
@_require_write_approval
def log_decision(decision_name: str, metric_name: str, baseline_val: float,
                 target_val: float, review_date: str, metric_sql: str = "",
                 metric_direction: str = "higher", notes: str = "",
                 domain: str = "", feature_key: str = "",
                 insight_ids: list[int] | None = None,
                 supersedes_decision_id: int | None = None) -> dict:
    """Ghi quyết định mới vào decision audit trail (closed-loop) và đồng bộ Hybrid Memory.
    review_date dạng YYYY-MM-DD. metric_direction: higher|lower.
    Convention khớp scripts/track_decisions.py: logged_at là date,
    direction phải higher|lower, cảnh báo nếu target đi ngược baseline."""
    if metric_direction not in ("higher", "lower"):
        return {"error": "metric_direction chỉ nhận 'higher' hoặc 'lower'"}
    if metric_direction == "higher" and target_val < baseline_val:
        return {"error": "direction='higher' nhưng target < baseline - kiểm tra lại"}
    if metric_direction == "lower" and target_val > baseline_val:
        return {"error": "direction='lower' nhưng target > baseline - kiểm tra lại"}
    ws = _ws()
    db = ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
    cfg = _cfg()
    _proj = cfg.get("project") or {}
    if not isinstance(_proj, dict):
        _proj = {"name": str(_proj)}
    domain = domain or _proj.get("domain", "")
    logged_at = datetime.now().strftime("%Y-%m-%d")
    conn = sqlite3.connect(db)
    conn.execute("""CREATE TABLE IF NOT EXISTS decision_audit_trail (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        logged_at TEXT NOT NULL, domain TEXT NOT NULL,
        decision_name TEXT NOT NULL, metric_name TEXT NOT NULL,
        metric_direction TEXT NOT NULL DEFAULT 'higher',
        metric_sql TEXT DEFAULT '', baseline_val REAL NOT NULL,
        target_val REAL NOT NULL, actual_val REAL DEFAULT NULL,
        review_date TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'IN_PROGRESS',
        notes TEXT DEFAULT '')""")
    cur = conn.execute(
        """INSERT INTO decision_audit_trail
           (logged_at, domain, decision_name, metric_name, metric_direction,
            metric_sql, baseline_val, target_val, review_date, status, notes)
           VALUES (?,?,?,?,?,?,?, ?,?,'IN_PROGRESS',?)""",
        (logged_at, domain, decision_name,
         metric_name, metric_direction, metric_sql, baseline_val, target_val,
         review_date, notes))
    conn.commit()
    new_id = cur.lastrowid
    from .memory import sync_decision_node
    sync_decision_node(
        conn,
        decision_id=new_id,
        decision_name=decision_name,
        metric_name=metric_name,
        baseline_val=baseline_val,
        target_val=target_val,
        status="IN_PROGRESS",
        logged_at=logged_at,
        notes=notes,
        feature_key=feature_key,
        insight_ids=insight_ids,
        supersedes_decision_id=supersedes_decision_id,
    )
    conn.close()
    return {"id": new_id, "status": "IN_PROGRESS",
            "message": f"Đã log quyết định #{new_id}: {decision_name}"}


@mcp.tool()
def get_project_profile() -> dict:
    """Project profile non-secret: tên, domain, owner, North Star, funnel stages,
    trạng thái bật/tắt các nguồn dữ liệu."""
    cfg = _cfg()
    ds = cfg.get("data_sources") or {}
    src = {}
    for name in ("ga4", "gsc", "gtm", "bing_webmaster", "clarity", "meta_ads", "google_ads", "mcp"):
        c = ds.get(name) or {}
        src[name] = {"enabled": c.get("enabled"),
                     "detail": {k: v for k, v in c.items()
                                if k not in ("api_adapter", "csv_adapter", "event_map",
                                             "credentials_env", "service_account_email",
                                             "export_path")}}
    return {
        "project": cfg.get("project"),
        "north_star": (cfg.get("metrics") or {}).get("north_star"),
        "funnel_stages": cfg.get("funnel_stages"),
        "search_demand_keywords": cfg.get("search_demand_keywords"),
        "ingest": cfg.get("ingest"),
        "data_sources": src,
        "ai_pm": cfg.get("ai_pm"),
    }


@mcp.tool()
def search_knowledge(query: str, limit: int = 10) -> list:
    """Tìm keyword trong các file knowledge đã đăng ký (registry paths).
    Trả về path + đoạn trích khớp."""
    ws = _ws()
    reg_path = ws / "00_HARNESS_CORE" / "knowledge_registry.yaml"
    paths = []
    if reg_path.is_file():
        try:
            reg = yaml.safe_load(reg_path.read_text(encoding="utf-8")) or {}
            paths = [e.get("path") for e in reg.get("entries", []) if e.get("path")]
        except Exception:
            paths = []
    if not paths:
        paths = ["AGENTS.md", "ONBOARDING.md", "CODEBASE_MANIFEST.md"]
    q = query.lower()
    hits = []
    for rel in paths:
        f = ws / rel
        if not f.is_file() or f.suffix not in (".md", ".yaml", ".py"):
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if q in line.lower():
                hits.append({"path": rel, "line": i,
                             "excerpt": line.strip()[:200]})
                if len(hits) >= limit:
                    return hits
    return hits


@mcp.tool()
def query_index_coverage(only_issues: bool = True, limit: int = 20) -> dict:
    """Trả về tổng quan Index Coverage mới nhất từ fact_index_daily."""
    from .workspace import collect_index_coverage
    return collect_index_coverage(_ws(), only_issues=only_issues, limit=limit)


@mcp.tool()
def get_web_health_summary() -> dict:
    """Tóm tắt gọn kết quả scan web (reports/web_scan.json) và CWV (reports/cwv.json)."""
    from .workspace import collect_web_health_summary
    return collect_web_health_summary(_ws())


@mcp.tool()
def agent_preflight(allow_stale: bool = False) -> dict:
    """Preflight các cổng agent: context, dataset, MCP, CLI, eval routing, freshness, capability, safety, evidence, docs, skills.
    allow_stale=True: override dataset cũ quá 7 ngày (phải ghi nhận trong báo cáo)."""
    from .preflight import build_preflight
    return build_preflight(_ws(), allow_stale=allow_stale)


@mcp.tool()
def daily_ops_check(days: int = 7) -> dict:
    """Daily ops check xuyên kênh (read-only): dataset, ads theo nguồn (spend/CPA kỳ này so kỳ trước),
    search clicks và keyword tụt, quyết định quá hạn review, approval đang chờ người duyệt."""
    from .daily_check import build_daily_check
    db = _ws() / "07_ANALYTICS" / "data" / "analytics.sqlite"
    return build_daily_check(db, days=days)


@mcp.tool()
def propose_change_set(platform: str, action: str, target_id: str,
                       params: dict | None = None) -> dict:
    """Tạo đề xuất thay đổi ads (chưa áp dụng). params quy ước before/after. Ngân sách lệch quá 20% bị chặn ngay."""
    from .change_sets import create_change_set
    db = _ws() / "07_ANALYTICS" / "data" / "analytics.sqlite"
    try:
        return create_change_set(db, platform, action, str(target_id), params or {})
    except ValueError as exc:
        return {"error": str(exc)}


@mcp.tool()
def preview_change_set(change_set_id: int) -> dict:
    """Xem trước thay đổi của một change set theo từng trường before -> after."""
    from .change_sets import preview_change_set as _preview
    db = _ws() / "07_ANALYTICS" / "data" / "analytics.sqlite"
    try:
        return _preview(db, change_set_id)
    except ValueError as exc:
        return {"error": str(exc)}


@mcp.tool()
@_require_write_approval
def apply_change_set(change_set_id: int, live: bool = False) -> dict:
    """Áp dụng change set sau khi người thật duyệt. Mặc định dry-run; live=True fail-closed khi thiếu credential.
    Approval gắn thêm change_set_id trong detail (ngoài fingerprint của gate)."""
    from .change_sets import apply_change_set as _apply
    db = _ws() / "07_ANALYTICS" / "data" / "analytics.sqlite"
    try:
        return _apply(db, change_set_id, live=live)
    except ValueError as exc:
        return {"error": str(exc)}


@mcp.tool()
def rollback_change_set(change_set_id: int) -> dict:
    """Tạo change set đảo ngược cho bản đã áp dụng. Bản đảo ngược vẫn cần duyệt riêng trước khi apply."""
    from .change_sets import rollback_change_set as _rollback
    db = _ws() / "07_ANALYTICS" / "data" / "analytics.sqlite"
    try:
        return _rollback(db, change_set_id)
    except ValueError as exc:
        return {"error": str(exc)}


@mcp.tool()
def list_projects(projects_dir: str = "") -> dict:
    """Portfolio nhiều dự án: liệt kê workspace con kèm dataset, quyết định mở/quá hạn và sức khỏe Knowledge Base từng dự án (read-only)."""
    from .portfolio import list_projects as _list_projects
    return _list_projects(projects_dir)


@mcp.tool()
def get_session_context() -> dict:
    """Gói ngữ cảnh khởi động 1 lần gọi: trạng thái template/instance, dataset, decisions và tín hiệu xấu."""
    from .workspace import collect_session_context
    return collect_session_context(_ws())


@mcp.tool()
def audit_seo() -> dict:
    """Lệnh '@product-os audit-seo': audit brief tổng hợp từ dữ liệu hiện có.

    Đọc reports/web_scan.json (nếu đã chạy product-os scan), reports/cwv.json
    và fact_index_daily (nếu đã chạy ingest gsc-inspect). Nhóm findings theo
    severity, chỉ ra action ưu tiên. Không tự chạy scan - muốn dữ liệu mới
    hãy chạy product-os scan / cwv / ingest gsc-inspect trước."""
    from .workspace import collect_index_coverage, collect_web_health_summary
    ws = _ws()
    health = collect_web_health_summary(ws)
    coverage = collect_index_coverage(ws, only_issues=False, limit=50)

    scan = health.get("web_scan") or {}
    issues = scan.get("top_issues") or []
    by_sev = {}
    for i in issues:
        by_sev.setdefault(i.get("severity") or "unknown", []).append(i.get("code"))

    cwv = health.get("cwv") or {}
    cwv_bad = [r for r in (cwv.get("results") or [])
               if r.get("ok") is False or (r.get("lcp") or 0) > 2.5]

    return {
        "workspace": str(ws),
        "has_scan": bool(scan),
        "scan_pages": scan.get("pages_scanned"),
        "issues_by_severity": {k: len(v) for k, v in by_sev.items()},
        "top_issues": issues[:10],
        "cwv_checked": cwv.get("urls_checked", 0),
        "cwv_failing": [{"url": r.get("url"), "lcp": r.get("lcp"),
                         "perf": r.get("perf")} for r in cwv_bad[:10]],
        "index_coverage": {
            "total_urls": coverage.get("total_urls"),
            "passed": coverage.get("passed"),
            "issues_count": coverage.get("issues_count"),
            "issue_rows": coverage.get("rows", [])[:10],
        },
        "next_steps": [
            "Chưa có scan? chạy: product-os scan --url <site>",
            "Chưa có CWV? chạy: product-os cwv --from-gsc (cần PSI_API_KEY)",
            "Chưa có index data? chạy: product-os ingest gsc-inspect",
            "Sau đó đọc skill seo-technical-audit để audit sâu từng nhóm lỗi",
        ],
    }


@mcp.tool()
def check_funnel(feature_id: str = "", days: int = 0) -> dict:
    """Lệnh '@product-os check-funnel': funnel health per feature.

    Trả visits -> engagements -> conversions -> revenue, CVR từng bước và
    chỉ ra feature/step có drop-off lớn nhất so với baseline. days>0 giới
    hạn N ngày gần nhất thay vì all-time."""
    conn = _db()
    sql = """
        SELECT f.feature_id, f.feature_name, f.category,
               SUM(d.step_1_visits) visits, SUM(d.step_2_engagements) engagements,
               SUM(d.step_3_conversions) conversions,
               SUM(d.step_4_value_events) value_events,
               SUM(d.revenue_vnd) revenue
        FROM dim_features f LEFT JOIN fact_funnel_daily d
          ON f.feature_id = d.feature_id
        WHERE 1=1"""
    params = []
    if feature_id:
        sql += " AND d.feature_id = ?"
        params.append(feature_id)
    if days and days > 0:
        sql += " AND d.date >= date('now', ?)"
        params.append(f"-{days} days")
    sql += " GROUP BY f.feature_id ORDER BY visits DESC"
    rows = [dict(r) for r in conn.execute(sql, params)]
    conn.close()

    for r in rows:
        v = r.get("visits") or 0
        e = r.get("engagements") or 0
        c = r.get("conversions") or 0
        r["engagement_cvr_pct"] = round(e / v * 100, 2) if v else None
        r["visit_to_conversion_cvr_pct"] = round(c / v * 100, 2) if v else None
        r["engagement_to_conversion_cvr_pct"] = round(c / e * 100, 2) if e else None

    # Tìm bottleneck: bước có CVR thấp nhất trong các feature có traffic
    bottlenecks = []
    for r in rows:
        if not r.get("visits"):
            continue
        steps = [("engagement", r.get("engagement_cvr_pct")),
                 ("conversion", r.get("engagement_to_conversion_cvr_pct"))]
        worst = min((s for s in steps if s[1] is not None), key=lambda s: s[1], default=None)
        if worst:
            bottlenecks.append({"feature": r.get("feature_name"),
                                "worst_step": worst[0], "cvr_pct": worst[1]})
    bottlenecks.sort(key=lambda b: b["cvr_pct"])
    return {"features": rows, "bottlenecks": bottlenecks[:5],
            "note": "CVR = conversions/visits và engagements/conversions; so sánh cùng kỳ trước khi kết luận"}


@mcp.tool()
def draft_prd(feature_name: str = "", problem: str = "") -> dict:
    """Lệnh '@product-os draft-prd': trả PRD master template + hướng dẫn.

    Đọc 06_PRD_SPECS/PRD_MASTER_TEMPLATE.md từ kernel. Truyền feature_name /
    problem để nhận checklist điền sẵn các mục đó."""
    tpl_path = KERNEL_ROOT / "06_PRD_SPECS" / "PRD_MASTER_TEMPLATE.md"
    sample_path = KERNEL_ROOT / "06_PRD_SPECS" / "sample_feature_prd.md"
    out = {
        "template_path": str(tpl_path),
        "sample_path": str(sample_path),
        "feature_name": feature_name or None,
        "problem": problem or None,
        "instructions": [
            "Copy PRD_MASTER_TEMPLATE.md thành file PRD trong repo (vd docs/prd/<feature>.md)",
            "Điền JTBD trước, sau đó mới tới solution - tránh solution-first",
            "Tracking plan bắt buộc: event name, trigger, params, owner trước khi dev build",
            "Gắn North Star metric + guardrail metric trước khi approve",
            "Reference sample_feature_prd.md để xem format đã điền",
        ],
    }
    if tpl_path.is_file():
        content = tpl_path.read_text(encoding="utf-8")
        out["template"] = content[:20000]
        out["template_truncated"] = len(content) > 20000
    return out


@mcp.tool()
@_require_write_approval
def log_insight(pain_point: str, source: str = "interview", segment: str = "",
                feature_key: str = "", evidence_quote: str = "",
                severity: int = 3) -> dict:
    """Ghi nhận 1 customer insight mới vào analytics.sqlite và đồng bộ Hybrid Memory.
    source: interview | support_ticket | survey | review. severity: 1..5."""
    ws = _ws()
    db = ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
    if not db.is_file():
        return {"error": f"Chưa có data mart: {db}. Chạy product-os setup trước."}
    conn = sqlite3.connect(db)
    from .memory import log_insight as _log_insight
    res = _log_insight(
        conn,
        pain_point=pain_point,
        source=source,
        segment=segment,
        feature_key=feature_key,
        evidence_quote=evidence_quote,
        severity=severity,
    )
    conn.close()
    return res


@mcp.tool()
def recall_memory(query: str = "", feature_key: str = "",
                  node_types: list[str] | None = None,
                  include_superseded: bool = False, as_of: str = "",
                  limit: int = 5) -> dict:
    """Truy xuất lịch sử quyết định và customer insight bằng FTS5 + Graph 1-hop.
    Mặc định lọc bỏ các quyết định đã bị thay thế (SUPERSEDED).
    as_of (YYYY-MM-DD): truy vấn trạng thái memory tại thời điểm đó."""
    conn = _db()
    from .memory import recall_memory as _recall_memory
    res = _recall_memory(
        conn,
        query=query,
        feature_key=feature_key,
        node_types=node_types,
        include_superseded=include_superseded,
        as_of=as_of or None,
        limit=limit,
    )
    conn.close()
    return res


@mcp.tool()
def feature_intelligence(days: int = 28) -> dict:
    """Sức khỏe funnel theo từng feature: visits, engagement, conversion, CVR,
    trend so với kỳ trước, số insight/decision gắn qua memory graph."""
    conn = _db()
    from .product_intel import feature_intelligence as _fi
    res = _fi(conn, days=days)
    conn.close()
    return res


@mcp.tool()
@_require_write_approval
def log_jtbd(situation: str, motivation: str, outcome: str, feature_key: str = "",
             workaround: str = "", evidence: str = "") -> dict:
    """Ghi nhận 1 Job-To-Be-Done có cấu trúc vào memory graph.
    situation/motivation/outcome là bắt buộc; workaround và evidence là tùy chọn."""
    ws = _ws()
    db = ws / "07_ANALYTICS" / "data" / "analytics.sqlite"
    if not db.is_file():
        return {"error": f"Chưa có data mart: {db}. Chạy product-os setup trước."}
    conn = sqlite3.connect(db)
    from .memory import log_jtbd as _log_jtbd
    res = _log_jtbd(
        conn, situation=situation, motivation=motivation, outcome=outcome,
        feature_key=feature_key, workaround=workaround, evidence=evidence,
    )
    conn.close()
    return res


@mcp.tool()
def generate_prd_brief(problem: str, feature_key: str = "", days: int = 28) -> dict:
    """Tạo dàn ý PRD deterministic từ evidence: customer insights, JTBD,
    decisions, search demand, striking distance, funnel baseline của feature."""
    conn = _db()
    from .product_intel import generate_prd_brief as _prd
    res = _prd(conn, problem=problem, feature_key=feature_key, days=days)
    conn.close()
    return res


@mcp.tool()
def recommend_initiatives(days: int = 28) -> dict:
    """Decision engine nhẹ: biến signals (striking distance, content decay,
    cannibalization, feature CVR gap, insight severity) thành initiative
    ứng viên có RICE score heuristic."""
    conn = _db()
    from .product_intel import recommend_initiatives as _rec
    res = _rec(conn, days=days)
    conn.close()
    return res


@mcp.tool()
def evaluate_ab_test(visitors_a: int, conversions_a: int,
                     visitors_b: int, conversions_b: int) -> dict:
    """Đánh giá ý nghĩa thống kê A/B test (two-proportion z-test).
    visitors/conversions của nhóm A (control) và B (variant)."""
    ws = _ws()
    for lib_dir in (ws / "scripts" / "lib",
                    Path(__file__).resolve().parents[2] / "scripts" / "lib"):
        if lib_dir.is_dir() and str(lib_dir) not in sys.path:
            sys.path.insert(0, str(lib_dir))
    from ab_test_evaluator import evaluate_ab_test as _eval
    res = _eval(visitors_a, conversions_a, visitors_b, conversions_b)
    if res is None:
        return {"error": "Không tính được - mẫu số bằng 0 hoặc dữ liệu không hợp lệ"}
    return res


def _ledger_db():
    """Path analytics.sqlite cho agent ledger; None nếu chưa có data mart."""
    try:
        db = _ws() / "07_ANALYTICS" / "data" / "analytics.sqlite"
    except RuntimeError:
        return None
    return db if db.is_file() else None


def _active_run_id() -> str:
    from .agent_runtime import _ACTIVE_RUN_ID, ensure_session_run
    db = _ledger_db()
    if db is None:
        return ""
    return ensure_session_run(db)


@mcp.tool()
def agent_run_start(goal: str = "", plan: list[str] | None = None) -> dict:
    """Mở agent run mới với goal + plan các bước dự kiến.
    Mọi MCP tool call sau đó tự được trace vào run này (resume được sau interruption)."""
    from .agent_runtime import _ACTIVE_RUN_ID, start_run
    db = _ledger_db()
    if db is None:
        return {"error": "Chưa có data mart - chạy product-os setup trước."}
    res = start_run(db, goal=goal, plan=plan)
    _ACTIVE_RUN_ID["id"] = res["run_id"]
    return res


@mcp.tool()
def agent_run_finish(status: str = "DONE", summary: str = "") -> dict:
    """Đóng agent run hiện tại. status: DONE | FAILED | PAUSED."""
    from .agent_runtime import _ACTIVE_RUN_ID, finish_run
    db = _ledger_db()
    rid = _ACTIVE_RUN_ID.get("id")
    if db is None or not rid:
        return {"error": "Chưa có run nào - gọi agent_run_start trước."}
    res = finish_run(db, rid, status=status, summary=summary)
    _ACTIVE_RUN_ID["id"] = None
    return res


@mcp.tool()
def agent_run_status(run_id: str = "") -> dict:
    """Trạng thái run + toàn bộ steps đã trace. run_id rỗng = run mới nhất."""
    from .agent_runtime import get_run
    db = _ledger_db()
    if db is None:
        return {"error": "Chưa có data mart."}
    return get_run(db, run_id=run_id)


@mcp.tool()
def agent_run_resume(run_id: str = "") -> dict:
    """Resume sau interruption: trả về steps đã xong, steps lỗi, plan còn lại
    và gợi ý bước tiếp theo."""
    from .agent_runtime import resume_run
    db = _ledger_db()
    if db is None:
        return {"error": "Chưa có data mart."}
    return resume_run(db, run_id=run_id)


@mcp.tool()
def agent_request_approval(action: str, detail: dict | None = None,
                           run_id: str = "") -> dict:
    """Xin phê duyệt cho action rủi ro trước khi thực thi.
    Human duyệt qua agent_resolve_approval."""
    from .agent_runtime import request_approval
    db = _ledger_db()
    if db is None:
        return {"error": "Chưa có data mart."}
    rid = run_id or _active_run_id()
    if not rid:
        return {"error": "Chưa có run - gọi agent_run_start trước."}
    return request_approval(db, rid, action=action, detail=detail)


@mcp.tool()
def agent_resolve_approval(approval_id: int, approve: bool,
                           note: str = "", resolved_by: str = "user") -> dict:
    """Human approve/reject approval request (approval_id từ agent_request_approval).
    resolved_by: danh tính người duyệt thật (mặc định 'user' cho tương thích cũ)."""
    from .agent_runtime import resolve_approval
    db = _ledger_db()
    if db is None:
        return {"error": "Chưa có data mart."}
    return resolve_approval(db, approval_id, approve=approve,
                            resolved_by=resolved_by or "user", note=note)


def _install_agent_tracing() -> None:
    """Wrap mọi MCP tool để auto-trace vào agent ledger (best-effort, không chặn)."""
    db = _ledger_db()
    if db is None:
        return
    try:
        from .agent_runtime import traced_call
        for tool in list(mcp._tool_manager._tools.values()):
            tool.fn = traced_call(db, None, tool.fn)
    except Exception:
        pass


def main() -> int:
    # Workspace root có thể truyền qua env trước khi server start
    _install_agent_tracing()
    mcp.run(transport="stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
