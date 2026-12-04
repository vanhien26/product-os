-- ==============================================================================
-- PRODUCT OS: ANALYTICAL DATA MART SCHEMA (SQLITE) - DOMAIN AGNOSTIC
-- ==============================================================================

-- 0. Bảng meta: chế độ dataset (empty | sample | real) - chống lẫn dữ liệu mẫu với dữ liệu thật
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- 1. Bảng danh mục tính năng / sản phẩm / use case
CREATE TABLE IF NOT EXISTS dim_features (
    feature_id TEXT PRIMARY KEY,
    feature_name TEXT NOT NULL,
    category TEXT NOT NULL,          -- ví dụ: 'onboarding', 'checkout', 'utility', 'retention'
    zone TEXT NOT NULL,              -- 'foundation', 'transformation', 'incubation', 'harvest'
    status TEXT NOT NULL,            -- 'active', 'testing', 'deprecated'
    created_at DATE NOT NULL
);

-- 2. Bảng số liệu phễu chuyển đổi hàng ngày (4 bước chuẩn)
CREATE TABLE IF NOT EXISTS fact_funnel_daily (
    date DATE NOT NULL,
    feature_id TEXT NOT NULL,
    step_1_visits INTEGER DEFAULT 0,         -- Lượt tiếp cận / hiển thị
    step_2_engagements INTEGER DEFAULT 0,    -- Tương tác sâu / trải nghiệm thử
    step_3_conversions REAL DEFAULT 0,       -- Hoàn tất hành động chuyển đổi chính (GA4/ads có thể trả số lẻ do attribution)
    step_4_value_events INTEGER DEFAULT 0,   -- Phát sinh giá trị / giao dịch / doanh thu
    revenue_vnd REAL DEFAULT 0,              -- Doanh thu (đơn vị tiền tệ của dự án, đổi tên nếu cần)
    PRIMARY KEY (date, feature_id),
    FOREIGN KEY (feature_id) REFERENCES dim_features(feature_id)
);

-- 3. Bảng nhu cầu thị trường / từ khóa / search demand (dùng cho SEO, ASO, marketplace...)
CREATE TABLE IF NOT EXISTS dim_search_demand (
    keyword TEXT PRIMARY KEY,
    feature_id TEXT,
    monthly_search_volume INTEGER DEFAULT 0,
    current_rank INTEGER DEFAULT 0,
    target_rank INTEGER DEFAULT 1,
    intent TEXT NOT NULL,            -- 'informational', 'navigational', 'transactional', 'commercial'
    FOREIGN KEY (feature_id) REFERENCES dim_features(feature_id)
);

-- 3b. Bảng số liệu search demand hàng ngày (Google Search Console export)
-- Dành cho dự án web có organic search; adapter: packs/web-analytics/ingest_gsc_csv.py
CREATE TABLE IF NOT EXISTS fact_search_daily (
    date DATE NOT NULL,
    keyword TEXT NOT NULL,
    clicks INTEGER DEFAULT 0,
    impressions INTEGER DEFAULT 0,
    ctr REAL DEFAULT 0,               -- CTR luôn là phần trăm (0-100); adapter chuẩn hóa, xem meta.gsc_ctr_unit
    position REAL DEFAULT 0,          -- thứ hạng trung bình
    page TEXT DEFAULT '',             -- URL landing tương ứng (nếu nguồn có)
    PRIMARY KEY (date, keyword, page)
);

-- AI citation export đã chuẩn hóa. Page và query là hai report view khác nhau;
-- không cộng chúng với nhau vì cùng một citation có thể xuất hiện ở cả hai view.
CREATE TABLE IF NOT EXISTS fact_ai_citations (
    source TEXT NOT NULL,             -- bing_ai_performance | clarity_ai_visibility
    period_start DATE NOT NULL,
    period_end DATE NOT NULL,
    report_view TEXT NOT NULL,        -- page | query
    page TEXT NOT NULL DEFAULT '',
    grounding_query TEXT NOT NULL DEFAULT '',
    citations INTEGER NOT NULL,
    PRIMARY KEY (source, period_start, period_end, report_view, page, grounding_query)
);

-- 3c. Bảng số liệu thương mại/e-commerce từ backend qua MCP (WooCommerce, Haravan,
-- Sapo, Strapi commerce...). Đây là NGUỒN DOANH THU THẬT - dùng đối soát với
-- revenue phía GA4 (fact_funnel_daily.revenue_vnd) để phát hiện tracking leak.
-- Adapter: packs/backend-mcp/ (khai báo theo backend_type trong config.yaml).
CREATE TABLE IF NOT EXISTS fact_commerce_daily (
    date DATE NOT NULL,
    feature_id TEXT NOT NULL,             -- map sang dim_features (product line, store, catalog...)
    orders INTEGER DEFAULT 0,
    revenue REAL DEFAULT 0,               -- đơn vị theo cột currency
    currency TEXT DEFAULT 'VND',
    source TEXT NOT NULL,                 -- 'woocommerce' | 'haravan' | 'sapo' | 'strapi' | 'mcp:<server>'
    raw_count INTEGER DEFAULT 0,          -- số bản ghi thô đã đọc (audit)
    PRIMARY KEY (date, feature_id, source),
    FOREIGN KEY (feature_id) REFERENCES dim_features(feature_id)
);

-- 4. Sổ cái đối soát quyết định closed-loop (track_decisions.py quản lý)
CREATE TABLE IF NOT EXISTS decision_audit_trail (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    logged_at TEXT NOT NULL,
    domain TEXT NOT NULL,
    decision_name TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    metric_direction TEXT NOT NULL DEFAULT 'higher',  -- 'higher' = cao hơn tốt, 'lower' = thấp hơn tốt
    metric_sql TEXT DEFAULT '',
    baseline_val REAL NOT NULL,
    target_val REAL NOT NULL,
    actual_val REAL DEFAULT NULL,
    review_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'IN_PROGRESS',
    notes TEXT DEFAULT ''
);

-- 5. Index coverage theo URL từ GSC URL Inspection API (ingest_gsc_inspect.py)
-- Quota thấp (~2000 req/ngày/property) -> chỉ inspect URL quan trọng hoặc theo lịch.
CREATE TABLE IF NOT EXISTS fact_index_daily (
    date TEXT NOT NULL,
    url TEXT NOT NULL,
    verdict TEXT,                -- PASS | PARTIAL | FAIL | NEUTRAL | VERDICT_UNSPECIFIED
    coverage_state TEXT,         -- vd: "Submitted and indexed", "Crawled - currently not indexed"
    indexing_state TEXT,         -- INDEXING_STATE_ALLOWED | BLOCKED_BY_META_TAG | ...
    robots_txt_state TEXT,       -- ALLOWED | DISALLOWED
    page_fetch_state TEXT,       -- SUCCESSFUL | SOFT_404 | BLOCKED_ROBOTS_TXT | ...
    google_canonical TEXT,       -- canonical Google tự chọn (khác user canonical = tín hiệu)
    last_crawl_time TEXT,
    PRIMARY KEY (date, url)
);

-- 6. View tính toán tỷ lệ chuyển đổi tự động
CREATE VIEW IF NOT EXISTS v_funnel_performance AS
SELECT
    f.feature_id,
    f.feature_name,
    f.category,
    f.zone,
    SUM(d.step_1_visits) AS total_visits,
    SUM(d.step_2_engagements) AS total_engagements,
    SUM(d.step_3_conversions) AS total_conversions,
    SUM(d.step_4_value_events) AS total_value_events,
    SUM(d.revenue_vnd) AS total_revenue,
    ROUND(CAST(SUM(d.step_2_engagements) AS REAL) / NULLIF(SUM(d.step_1_visits), 0) * 100, 2) AS engagement_cvr_pct,
    ROUND(CAST(SUM(d.step_3_conversions) AS REAL) / NULLIF(SUM(d.step_2_engagements), 0) * 100, 2) AS conversion_cvr_pct,
    ROUND(CAST(SUM(d.step_3_conversions) AS REAL) / NULLIF(SUM(d.step_1_visits), 0) * 100, 2) AS end_to_end_cvr_pct
FROM dim_features f
LEFT JOIN fact_funnel_daily d ON f.feature_id = d.feature_id
GROUP BY f.feature_id;

-- 7. Bảng chi tiêu & hiệu suất quảng cáo hàng ngày (Meta Ads, Google Ads...)
-- Dùng để đối soát reported_revenue (Pixel/CAPI) với doanh thu thật trong fact_commerce_daily.
CREATE TABLE IF NOT EXISTS fact_ads_daily (
    date DATE NOT NULL,
    source TEXT NOT NULL DEFAULT 'meta_ads',
    account_id TEXT NOT NULL DEFAULT '',
    campaign_id TEXT NOT NULL DEFAULT '',
    campaign_name TEXT NOT NULL DEFAULT '',
    adset_id TEXT NOT NULL DEFAULT '',
    adset_name TEXT NOT NULL DEFAULT '',
    spend REAL DEFAULT 0,
    currency TEXT DEFAULT 'VND',
    impressions INTEGER DEFAULT 0,
    clicks INTEGER DEFAULT 0,
    reach INTEGER DEFAULT 0,
    conversions REAL DEFAULT 0,            -- conversions từ ads platform, có thể lẻ (view-through attribution)
    reported_revenue REAL DEFAULT 0,
    PRIMARY KEY (date, source, account_id, campaign_id, adset_id)
);

-- 8. Lineage ingest: mỗi lần adapter ghi nhận 1 dòng (ai chạy, khoảng ngày, bao nhiêu rows).
-- mark_source_real() trong packs/web-analytics/_ingest_common.py tự ghi status='success'.
CREATE TABLE IF NOT EXISTS ingest_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at TEXT NOT NULL DEFAULT (datetime('now')),
    source TEXT NOT NULL,
    adapter TEXT DEFAULT '',
    date_from TEXT DEFAULT '',
    date_to TEXT DEFAULT '',
    rows_upserted INTEGER DEFAULT 0,
    status TEXT DEFAULT 'success',
    note TEXT DEFAULT ''
);

-- 9. View đối soát Ads Spend với doanh thu thật (Backend) và GA4 theo ngày.
-- GIỚI HẠN đã biết (không phải incremental/causal ROAS):
--   - Join date = date: bỏ qua attribution window (spend hôm nay có thể convert sau vài ngày).
--   - backend_revenue là TỔNG doanh thu mọi kênh, không chỉ revenue do ads mang lại.
--   - Chỉ trả ngày có ads spend; ngày có revenue không spend vắng mặt.
--   - Dùng làm sanity check cấp tổng, KHÔNG dùng kết luận hiệu quả từng campaign.
DROP VIEW IF EXISTS v_ads_blended_roas;
CREATE VIEW v_ads_blended_roas AS
WITH ads AS (
    SELECT date,
           SUM(spend) AS ad_spend,
           SUM(reported_revenue) AS ads_reported_revenue,
           SUM(conversions) AS ads_reported_conversions
    FROM fact_ads_daily
    GROUP BY date
),
commerce AS (
    SELECT date, SUM(revenue) AS backend_revenue, SUM(orders) AS backend_orders
    FROM fact_commerce_daily
    GROUP BY date
),
ga4 AS (
    SELECT date, SUM(revenue_vnd) AS ga4_revenue
    FROM fact_funnel_daily
    GROUP BY date
)
SELECT
    a.date,
    a.ad_spend,
    a.ads_reported_revenue,
    COALESCE(c.backend_revenue, 0) AS backend_revenue,
    COALESCE(g.ga4_revenue, 0) AS ga4_revenue,
    COALESCE(c.backend_orders, 0) AS backend_orders,
    ROUND(a.ads_reported_revenue / NULLIF(a.ad_spend, 0), 2) AS platform_roas,
    ROUND(COALESCE(c.backend_revenue, 0) / NULLIF(a.ad_spend, 0), 2) AS blended_roas
FROM ads a
LEFT JOIN commerce c ON a.date = c.date
LEFT JOIN ga4 g ON a.date = g.date;

-- 10. Hybrid Memory: customer_insights + Lightweight Temporal Graph + FTS5
CREATE TABLE IF NOT EXISTS customer_insights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    source TEXT NOT NULL,
    segment TEXT DEFAULT '',
    feature_key TEXT DEFAULT '',
    pain_point TEXT NOT NULL,
    evidence_quote TEXT DEFAULT '',
    severity INTEGER DEFAULT 3
);

CREATE TABLE IF NOT EXISTS memory_nodes (
    node_id TEXT PRIMARY KEY,
    node_type TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    status TEXT DEFAULT 'ACTIVE',
    valid_from TEXT NOT NULL,
    valid_to TEXT DEFAULT NULL
);

CREATE TABLE IF NOT EXISTS memory_edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    src_node TEXT NOT NULL,
    relation TEXT NOT NULL,
    dst_node TEXT NOT NULL,
    weight REAL DEFAULT 1.0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (src_node) REFERENCES memory_nodes(node_id),
    FOREIGN KEY (dst_node) REFERENCES memory_nodes(node_id)
);

CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
    node_id UNINDEXED,
    title,
    summary,
    tokenize='unicode61'
);

-- Audit trail cho thay đổi action queue qua UI (ai đổi, field nào, giá trị cũ -> mới)
CREATE TABLE IF NOT EXISTS action_queue_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    logged_at TEXT NOT NULL,
    item_index INTEGER NOT NULL,
    item_label TEXT DEFAULT '',
    changes TEXT NOT NULL,          -- JSON array [{field, old, new}]
    actor TEXT DEFAULT 'ui'
);
