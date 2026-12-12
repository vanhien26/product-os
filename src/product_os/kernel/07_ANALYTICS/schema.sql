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

-- 11. Backlink snapshot (pack seo-intelligence). Mỗi lần ingest = 1 snapshot_date;
-- so sánh 2 snapshot gần nhất để suy ra new/lost links. Nguồn: CSV export từ
-- Ahrefs/Semrush/Moz hoặc DataForSEO Backlinks API (adapter tương lai).
CREATE TABLE IF NOT EXISTS fact_backlink_snapshot (
    snapshot_date TEXT NOT NULL,        -- YYYY-MM-DD ngày chạy ingest
    source_url TEXT NOT NULL,           -- URL trang chứa link trỏ đi
    target_url TEXT NOT NULL,           -- URL được trỏ tới (thường là site mình)
    source_domain TEXT NOT NULL DEFAULT '',
    target_domain TEXT NOT NULL DEFAULT '',
    anchor_text TEXT DEFAULT '',
    link_type TEXT DEFAULT '',          -- dofollow | nofollow | ugc | sponsored
    rel_attr TEXT DEFAULT '',           -- giá trị thuộc tính rel thô
    source TEXT NOT NULL DEFAULT 'csv', -- csv | ahrefs | semrush | dataforseo
    PRIMARY KEY (snapshot_date, source_url, target_url)
);

-- 12. Keyword demand snapshot từ nguồn ngoài GSC (volume, độ khó, giá thầu).
-- Bổ sung cho dim_search_demand (danh mục keyword chiến lược): bảng này là
-- số liệu thị trường quan sát được theo thời gian.
CREATE TABLE IF NOT EXISTS fact_keyword_snapshot (
    snapshot_date TEXT NOT NULL,
    keyword TEXT NOT NULL,
    monthly_volume INTEGER DEFAULT 0,
    keyword_difficulty REAL DEFAULT 0,  -- 0-100 tuỳ nguồn, KHÔNG so sánh chéo provider
    cpc REAL DEFAULT 0,
    our_position REAL DEFAULT 0,        -- vị trí quan sát được (0 = không thấy top N)
    source TEXT NOT NULL DEFAULT 'csv',
    PRIMARY KEY (snapshot_date, keyword, source)
);

-- 13. SERP snapshot: ai đang rank cho keyword mục tiêu (competitor intelligence).
CREATE TABLE IF NOT EXISTS fact_serp_snapshot (
    snapshot_date TEXT NOT NULL,
    keyword TEXT NOT NULL,
    position INTEGER NOT NULL,
    domain TEXT NOT NULL,
    url TEXT DEFAULT '',
    title TEXT DEFAULT '',
    PRIMARY KEY (snapshot_date, keyword, position, domain)
);

-- 14. View backlink profile: tổng hợp snapshot MỚI NHẤT theo target_domain.
-- New/lost links không nằm trong view - tính động trong seo_impact.py bằng
-- cách so 2 snapshot_date gần nhất.
CREATE VIEW IF NOT EXISTS v_backlink_profile AS
SELECT target_domain,
       COUNT(DISTINCT source_domain) AS referring_domains,
       COUNT(*) AS total_links,
       ROUND(100.0 * SUM(CASE WHEN lower(link_type) = 'dofollow' THEN 1 ELSE 0 END)
             / NULLIF(COUNT(*), 0), 1) AS dofollow_pct,
       MAX(snapshot_date) AS snapshot_date
FROM fact_backlink_snapshot
WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_backlink_snapshot)
GROUP BY target_domain;

-- 15. View keyword -> business impact (ƯỚC LƯỢNG, attribution tỷ lệ).
-- est_revenue_vnd = clicks_keyword / total_clicks_28d * total_revenue_28d.
-- Đây là phân bổ tỷ lệ tuyến tính, KHÔNG phải attribution thật - dùng để xếp
-- hạng ưu tiên tương đối, không dùng kết luận doanh thu tuyệt đối.
-- opportunity_bucket: top3 | striking_distance (hạng 4-20, impressions >= 100) | other.
CREATE VIEW IF NOT EXISTS v_keyword_business_impact AS
WITH bounds AS (
    SELECT MAX(date) AS d FROM fact_search_daily
),
agg AS (
    SELECT keyword,
           SUM(clicks) clicks,
           SUM(impressions) imps,
           ROUND(SUM(position * impressions) / NULLIF(SUM(impressions), 0), 2) avg_pos,
           MAX(page) landing_page
    FROM fact_search_daily, bounds
    WHERE date >= date(bounds.d, '-28 days')
    GROUP BY keyword
),
tot AS (
    SELECT SUM(clicks) total_clicks FROM fact_search_daily, bounds
    WHERE date >= date(bounds.d, '-28 days')
),
rev AS (
    SELECT SUM(revenue_vnd) total_revenue FROM fact_funnel_daily
    WHERE date >= date((SELECT MAX(date) FROM fact_funnel_daily), '-28 days')
)
SELECT a.keyword,
       a.clicks,
       a.imps,
       a.avg_pos,
       a.landing_page,
       ROUND(100.0 * a.clicks / NULLIF(t.total_clicks, 0), 2) AS traffic_share_pct,
       ROUND(a.clicks * 1.0 / NULLIF(t.total_clicks, 0) * r.total_revenue, 0) AS est_revenue_vnd,
       CASE
           WHEN a.avg_pos <= 3 THEN 'top3'
           WHEN a.avg_pos BETWEEN 4 AND 20 AND a.imps >= 100 THEN 'striking_distance'
           ELSE 'other'
       END AS opportunity_bucket
FROM agg a CROSS JOIN tot t CROSS JOIN rev r;
