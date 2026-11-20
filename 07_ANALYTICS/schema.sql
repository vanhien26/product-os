-- ==============================================================================
-- UNIVERSAL PRODUCT OS: ANALYTICAL DATA MART SCHEMA (SQLITE)
-- ==============================================================================

-- 1. Bảng danh mục tính năng / sản phẩm
CREATE TABLE IF NOT EXISTS dim_features (
    feature_id TEXT PRIMARY KEY,
    feature_name TEXT NOT NULL,
    category TEXT NOT NULL,          -- e.g. 'onboarding', 'checkout', 'utility', 'retention'
    zone TEXT NOT NULL,              -- 'foundation', 'transformation', 'incubation', 'harvest'
    status TEXT NOT NULL,            -- 'active', 'testing', 'deprecated'
    created_at DATE NOT NULL
);

-- 2. Bảng số liệu phễu chuyển đổi hàng ngày
CREATE TABLE IF NOT EXISTS fact_funnel_daily (
    date DATE NOT NULL,
    feature_id TEXT NOT NULL,
    step_1_visits INTEGER DEFAULT 0,         -- Khách ghé thăm / lượt xem
    step_2_engagements INTEGER DEFAULT 0,    -- Tương tác sâu / bấm dùng thử
    step_3_conversions INTEGER DEFAULT 0,    -- Đăng ký thành công / hoàn tất bước chính
    step_4_value_events INTEGER DEFAULT 0,   -- Phát sinh giao dịch / tạo doanh thu
    revenue_vnd REAL DEFAULT 0,              -- Doanh thu phát sinh (nếu có)
    PRIMARY KEY (date, feature_id),
    FOREIGN KEY (feature_id) REFERENCES dim_features(feature_id)
);

-- 3. Bảng nhu cầu tìm kiếm và từ khóa thị trường
CREATE TABLE IF NOT EXISTS dim_search_demand (
    keyword TEXT PRIMARY KEY,
    feature_id TEXT,
    monthly_search_volume INTEGER DEFAULT 0,
    current_rank INTEGER DEFAULT 0,
    target_rank INTEGER DEFAULT 1,
    intent TEXT NOT NULL,            -- 'informational', 'navigational', 'transactional'
    FOREIGN KEY (feature_id) REFERENCES dim_features(feature_id)
);

-- 4. View tính toán tỷ lệ chuyển đổi tự động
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
