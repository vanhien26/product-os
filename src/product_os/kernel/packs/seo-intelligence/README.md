# Pack: seo-intelligence

Dữ liệu SEO bên ngoài bổ sung cho Data Mart: backlink profile, keyword demand
thị trường, SERP competitor. Kết hợp với `packs/web-analytics` (GSC/GA4 - dữ
liệu first-party) để trả lời câu hỏi business impact thay vì chỉ ranking.

## Nguyên tắc chi phí: FREE-ONLY

Pack này **không tích hợp bất kỳ API trả phí nào**. Toàn bộ adapter nhận CSV
export - user tự export từ tool họ đang có (kể cả free tier) hoặc nguồn mở.
Không có code gọi network, không API key, không subscription.

Nguồn dữ liệu miễn phí user có thể dùng:
- Google Search Console + GA4 (đã có trong pack web-analytics) - free chính chủ
- Google Keyword Planner - free khi có Google Ads account
- Common Crawl (index.org) - dataset link graph toàn web, free
- CSV export thủ công từ Ahrefs/Semrush/Moz free tier (giới hạn rows nhưng đủ demo)

## Adapters (CSV trước, API sau)

| Lệnh | Bảng | Nguồn gợi ý |
|------|------|-------------|
| `ingest_backlinks_csv.py` | `fact_backlink_snapshot` | Export Ahrefs/Semrush/Moz "Backlinks" report, hoặc DataForSEO Backlinks API |
| `ingest_keywords_csv.py` | `fact_keyword_snapshot` | Export "Keywords overview" / Keyword Planner / DataForSEO Keywords Data |
| `ingest_serp_csv.py` | `fact_serp_snapshot` | Export SERP analysis (top 10-20/keyword) từ bất kỳ SEO tool nào |

Qua CLI: `product-os ingest backlinks-csv|keywords-csv|serp-csv <file.csv>`

## Views & phân tích

- `v_backlink_profile`: referring domains, tổng links, % dofollow theo
  `target_domain` (snapshot mới nhất).
- `v_keyword_business_impact`: clicks/impressions/position 28 ngày từ GSC x
  tỷ trọng traffic x revenue funnel -> `est_revenue_vnd` (ƯỚC LƯỢNG phân bổ
  tỷ lệ, không phải attribution thật) + `opportunity_bucket`.
- `src/product_os/seo_impact.py`: new/lost backlinks giữa 2 snapshot, top
  anchor, keyword gap so với SERP đối thủ, metric glossary dịch sang business.

## Quy tắc diễn giải (bắt buộc)

- `est_revenue_vnd` chỉ dùng xếp hạng tương đối keyword/page, cấm kết luận
  "keyword X tạo ra Y đồng".
- `keyword_difficulty` không so sánh chéo provider.
- Mọi chỉ số SEO trong report/UI phải kèm baseline so sánh và 1 hành động gợi ý
  (xem `metric_glossary` trong seo_impact.py).
