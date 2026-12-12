# ĐẶC TẢ KỸ THUẬT SKILL KEYWORD CLUSTERING & CONTENT STRATEGY

> **Phạm vi:** Pipeline xử lý dữ liệu từ khóa thô (CSV inventory) thành cụm ngữ nghĩa (Keyword Clustering), đánh giá tiềm năng (KD, Opportunity Score), chống ăn thịt từ khóa (Cannibalization Shield) và gợi ý Direct Answer cho GEO.
> **Nguyên tắc:** Skill là domain-agnostic. Mọi tri thức ngành (sector, archetype, từ điển đồng nghĩa, luật outlier) nằm trong `scripts/domain_profile.json`, không hardcode trong engine.

---

## 1. KIẾN TRÚC HIỆN HỮU

```
┌──────────────────────────────────────────────────────────────────┐
│ 1. KHO DỮ LIỆU THÔ (RAW INVENTORY - do người dùng cung cấp)      │
│    File CSV bất kỳ với cột: Keyword, Volume, CPC,               │
│    PPC Competition (tùy chọn: Trending, Intent...)               │
└──────────────────────────────┬───────────────────────────────────┘
                               │
                               ▼
┌──────────────────────────────────────────────────────────────────┐
│ 2. ENGINE XỬ LÝ (scripts/keyword_intelligence.py +               │
│    keyword_cluster_engine.py)                                    │
│    - normalize_text: lowercase, sửa lỗi Telex, gộp khoảng trắng  │
│    - clean_val: bóc tách công thức Excel '="val"'                │
│    - MultiSignalIntentClassifier: 5 intent có trọng số           │
│    - calculate_kd / calculate_opportunity_score / classify_quadrant│
│    - SemanticDomainFilter + SERPCannibalizationShield            │
│    - GEODirectAnswerGenerator (snippet + entity factsheet)       │
└──────────────────────────────┬───────────────────────────────────┘
                               │
                               ▼
┌──────────────────────────────────────────────────────────────────┐
│ 3. DOMAIN PROFILE (scripts/domain_profile.json)                  │
│    Toàn bộ tri thức ngành: sector_hub_map, cross_sector_rules,    │
│    cross_domain_outliers, theme_outlier_rules, synonym_map,      │
│    intent_signals, cluster_patterns, archetype_keywords,         │
│    archetype_snippets, archetype_factsheets                      │
└──────────────────────────────────────────────────────────────────┘
```

---

## 2. DOMAIN PROFILE - CẤU TRÚC CẤU HÌNH

Engine đọc profile theo thứ tự ưu tiên:

1. Biến môi trường `PRODUCT_OS_DOMAIN_PROFILE` (đường dẫn tuyệt đối tới file JSON bất kỳ).
2. `scripts/domain_profile.json` (cạnh engine - file riêng của người dùng, không commit).
3. `scripts/domain_profile.example.json` (fallback generic đi kèm repo).

Nếu không có file nào, engine chạy với fallback tối thiểu (vẫn phân loại intent, chấm điểm, cluster được nhưng không có archetype/snippet riêng).

### Các key trong profile

| Key | Vai trò | Ví dụ |
|-----|---------|-------|
| `target_domain` | Domain mục tiêu cho SERP shield | `"example.com"` |
| `sector_hub_map` | Map sector -> hub cha (name/url/anchor) cho Internal Linking | `{"guide": {"name": "Kiến thức", "url": "/kien-thuc", "anchor": "Bài viết kiến thức"}}` |
| `cross_sector_rules` | Luật cầu nối xuyên sector: cặp sector + trigger tokens | `[{"sectors": ["a","b"], "triggers": ["review"]}]` |
| `cross_domain_outliers` | Từ khóa "alien" theo sector cần loại | `{"product": ["lừa đảo"]}` |
| `theme_outlier_rules` | Luật riêng theo usecase_slug: `required_any`, `blocked_terms` | `{"theme-x": {"required_any": [...]}}` |
| `synonym_map` | Mở rộng từ điển đồng nghĩa entity | `{"ten-viet-tat": "ten-day-du"}` |
| `intent_signals` | Mở rộng keyword tín hiệu intent | `{"Commercial": {"keywords": [...]}}` |
| `cluster_patterns` | Mẫu cụm cho keyword_cluster_engine | `{"So sánh": ["so sanh", "review"]}` |
| `archetype_keywords` | Map archetype -> danh sách từ khóa nhận diện | `{"guide_comparison": ["so sanh"]}` |
| `archetype_snippets` | Template Direct Answer 40-70 từ, hỗ trợ `{kw}`, `{usecase_name}`, `{sector}` | xem example json |
| `archetype_factsheets` | Bảng entity facts theo archetype: list `{entity_field, value}` | xem example json |

---

## 3. CÁCH DÙNG

### 3.1. Phân tích một file CSV

```bash
./.venv/bin/python src/product_os/kernel/.agents/skills/keyword-clustering-strategy/scripts/keyword_cluster_engine.py "<duong_dan_file>.csv"
```

Trả về: tổng số từ khóa, tổng search volume, phân bổ topic cluster, top từ khóa theo Opportunity Score kèm KD và quadrant.

### 3.2. Cấu hình ngành của bạn

```bash
cp src/product_os/kernel/.agents/skills/keyword-clustering-strategy/scripts/domain_profile.example.json \
   src/product_os/kernel/.agents/skills/keyword-clustering-strategy/scripts/domain_profile.json
# rồi chỉnh sửa nội dung theo ngành
```

Hoặc trỏ env: `export PRODUCT_OS_DOMAIN_PROFILE=/path/to/my_profile.json`.

---

## 4. LỘ TRÌNH TỐI ƯU (ROADMAP)

1. **Entity extraction động:** hiện `cluster_patterns` là pattern tĩnh từ profile; bước tiếp theo là tự bóc tách n-gram tần suất cao từ chính file CSV khi profile không khai báo `cluster_patterns`.
2. **Semantic distance check:** so độ tương đồng ngữ nghĩa giữa keyword con với pillar/theme để cảnh báo outlier tự động thay vì chỉ dựa vào từ điển.
3. **Export JSON chunks:** thêm cờ `--export` xuất cluster summary dạng JSON để web hub hoặc tool khác consume.
4. **SERP fingerprint mở rộng:** `SERPCannibalizationShield` hiện dựa trên token overlap; có thể bổ sung fingerprint từ SERP CSV đã ingest qua pack `seo-intelligence`.

---

## 5. QUY TẮC BẮT BUỘC

1. **Python Environment:** Luôn dùng `./.venv/bin/python` từ repo root.
2. **SSOT Rule:** Volume, CPC, competition lấy từ CSV đầu vào, không tự bịa.
3. **Domain knowledge ra profile:** Không thêm sector/archetype/factsheet hardcode vào engine - mọi thứ đi qua `domain_profile.json`.
4. **Zero Cannibalization:** Mỗi search intent chỉ gán cho 1 URL đích.
5. **Không dùng Emoji** trong output bảng biểu; không dùng từ "sàn" (dùng "toàn Website", "Kênh Web", "Web Platform").
