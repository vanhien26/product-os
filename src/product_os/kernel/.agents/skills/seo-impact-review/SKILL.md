---
name: seo-impact-review
description: Review SEO gắn business outcome - keyword nào tạo impact, backlink nào đáng giá, đối thủ đang chiếm gì. Trigger khi user hỏi "keyword nào quan trọng", "backlink có tác dụng không", "đối thủ đang làm gì", "SEO impact", "tại sao traffic không ra tiền".
---

# SKILL: SEO IMPACT REVIEW (/seo-impact-review)

## 1. MỤC TIÊU
Trả lời câu hỏi business của PM: "tuần này làm gì để tăng người dùng/doanh thu",
không phải "ranking đang thế nào". Mọi chỉ số SEO phải qua tầng dịch:

```
data thô (GSC/backlink/SERP) -> chỉ số có baseline -> quy đổi business -> hành động có owner
```

## 2. NGUYÊN TẮC BẮT BUỘC

- **Cấm số trần:** mọi con số phải kèm so sánh (kỳ trước, đối thủ, vị trí kỳ vọng).
- **est_revenue_vnd là ước lượng phân bổ tỷ lệ** (clicks/total_clicks x revenue),
  chỉ dùng xếp hạng tương đối giữa các keyword. CẤM viết "keyword X tạo Y đồng".
- **keyword_difficulty không so sánh chéo provider** (Ahrefs vs Semrush khác thang).
- **DR/UR/domain authority không đưa vào output** - chỉ giữ trong scoring nội bộ.
- Mỗi phát hiện phải kết thúc bằng 1 hành động cụ thể gán được owner.

## 3. NGUỒN DỮ LIỆU

| Nguồn | Bảng/View | Adapter |
|-------|-----------|---------|
| GSC organic (first-party) | `fact_search_daily`, `v_keyword_business_impact` | `ingest gsc` / `ingest gsc-csv` |
| Funnel + revenue | `fact_funnel_daily`, `fact_commerce_daily` | `ingest ga4`, commerce pack |
| Backlink ngoài | `fact_backlink_snapshot`, `v_backlink_profile` | `ingest backlinks-csv` |
| Keyword demand ngoài | `fact_keyword_snapshot` | `ingest keywords-csv` |
| SERP đối thủ | `fact_serp_snapshot` | `ingest serp-csv` |

Read-model tổng hợp: `product_os.seo_impact.get_seo_impact(conn)` hoặc
UI tab "SEO Impact" (`product-os ui` -> /api/seo-impact).

## 4. QUY TRÌNH

### Bước 1 - Preflight
```bash
./.venv/bin/product-os agent-check   # analysis_allowed phải = true
./.venv/bin/product-os doctor        # kiểm tra dataset_mode, credentials
```

### Bước 2 - Nạp đủ nguồn tối thiểu
- Bắt buộc: GSC + GA4 (đã có trong pack web-analytics).
- Bổ sung nếu có: backlinks-csv, keywords-csv, serp-csv.
- Thiếu nguồn nào -> nói rõ trong output, không bịa.

### Bước 3 - Truy vấn impact
```python
from product_os import seo_impact
conn = sqlite3.connect("07_ANALYTICS/data/analytics.sqlite")
data = seo_impact.get_seo_impact(conn)
```
Hoặc qua UI: tab SEO Impact hiển thị sẵn glossary + 4 nhóm phân tích.

### Bước 4 - Diễn giải theo glossary
Đối chiếu `seo_impact.METRIC_GLOSSARY`: mỗi metric có `meaning` / `so_what` /
`action`. Output bắt buộc dùng format:

```
[Action Title] - kết luận 1 câu
What: dữ kiện sạch kèm baseline
So What: tác động tới funnel/business metric
Now What: hành động + owner đề xuất + deadline gợi ý
```

### Bước 5 - Đối chiếu quyết định
- Phát hiện quan trọng -> đề xuất ghi vào `decision_audit_trail`
  (`product-os decide`) để closed-loop đo lại sau review_date.
- Initiative SEO mới -> `initiatives.json` để RICE chấm điểm.

## 5. CHECKLIST TRƯỚC KHI TRẢ LỜI

- [ ] dataset_mode = real (không phải sample/empty)?
- [ ] Mọi số liệu có baseline so sánh?
- [ ] est_revenue có ghi rõ "ước lượng tương đối"?
- [ ] Có ít nhất 1 hành động cụ thể, không chỉ mô tả hiện trạng?
- [ ] Metric khó hiểu đã dịch sang ngôn ngữ business (glossary)?
