# PACK: WEB-ANALYTICS (BASELINE CHO MỌI DỰ ÁN WEB)

Pack mặc định cho các dự án web. Khai báo data stack chuẩn: **GA4 + GSC + GTM**
làm nguồn dữ liệu và SSOT phân tích.

## Data stack chuẩn

| Nguồn | Vai trò | SSOT cho |
|---|---|---|
| **GA4** | Web analytics: sessions, users, events, funnel hành vi | `fact_funnel_daily` (visits/engagements/conversions/value_events) |
| **GSC** | Search performance: queries, clicks, impressions, position | `fact_search_daily` + `dim_search_demand` |
| **GTM** | Tag management: định nghĩa event schema bắn vào GA4 | event dictionary tham chiếu khi map funnel |

## Nguyên tắc SSOT

1. **Traffic/behavior chuẩn lấy từ GA4**, không lấy từ GSC. GSC chỉ đo organic search surface.
2. **Mọi event funnel phải được định nghĩa trong GTM trước**, rồi map sang GA4, rồi mới ingest vào Data Mart. Không đo event chưa qua GTM.
3. **Hai đường ingest được hỗ trợ:**
   - **API trực tiếp (khuyến nghị):** `ingest_ga4_api.py` + `ingest_gsc_api.py` dùng service account
     JSON qua env vars (`GA4_CREDENTIALS_PATH`/`GSC_CREDENTIALS_PATH` hoặc `GOOGLE_APPLICATION_CREDENTIALS`).
     Credentials KHÔNG BAO GIỜ commit vào repo.
   - **CSV export thủ công (fallback):** `ingest_ga4_csv.py` + `ingest_gsc_csv.py` - dùng khi
     policy tổ chức cấm gọi API hoặc cần audit tay.
4. Mọi adapter chỉ set `meta.dataset_mode='real'` và `meta.last_ingest_at` khi thực sự ghi được ít nhất 1 dòng.
   DB đang ở `dataset_mode='sample'` bị chặn ingest dữ liệu thật để tránh trộn nguồn.
5. Ingest API theo range là replace idempotent: adapter xóa đúng range trước khi ghi, không để sót dòng cũ.
   Ingest CSV là upsert theo khóa chính, không xóa các dòng ngoài file.

## Chống nhân bản số liệu

- Map có nhiều feature: mọi step `kind: metric` phải có `filter` (ví dụ `pagePath`).
  Metric toàn property như `sessions` không filter sẽ bị gán cho từng feature và cộng trùng khi tổng hợp.
- Revenue chỉ ghi khi scope được về feature qua `revenue.event` hoặc `revenue.filter`.
  Hai feature dùng cùng một revenue scope sẽ bị chặn.
- Phễu trộn metric-level (sessions) với event-level (eventCount) sẽ in cảnh báo vì CVR có thể vượt 100%.

## File trong pack

- `glossary.md` - thuật ngữ web analytics chuẩn + chỉ số + từ cấm.
- `seo_geo_review.md` - cách chuyển kết quả scan thành review SEO/GEO có bằng chứng và kế hoạch sửa.
- `ai_citations.md` - điều kiện kết nối Bing/Clarity, phân biệt citation với AI referral và CSV contract.
- `ingest_ai_citations_csv.py` - nạp citation CSV đã chuẩn hóa theo nguồn, kỳ và report view.
- `funnel.md` - funnel web chuẩn map vào 4 bước `fact_funnel_daily`.
- `ga4_event_map.example.yaml` - mẫu event map; copy thành `ga4_event_map.yaml` (gitignored) rồi điền.
- `ingest_ga4_api.py` - GA4 Data API -> `fact_funnel_daily` (service account + event map).
- `ingest_gsc_api.py` - GSC searchanalytics API -> `fact_search_daily` (chunk theo tháng, phân trang).
- `ingest_gsc_inspect.py` - GSC URL Inspection API -> `fact_index_daily`
  (verdict/coverage/canonical per URL; quota ~2000/ngày - chỉ top pages).
- `ingest_ga4_csv.py` - CSV chuẩn hóa -> `fact_funnel_daily` (fallback).
- `ingest_gsc_csv.py` - CSV export GSC -> `fact_search_daily` (fallback).
- `ingest_gtm_export.py` - GTM container export JSON -> `ga4_event_map.draft.yaml`
  (gợi ý event names + measurement IDs; không động DB, output gitignored).

## Cách dùng khi instantiate

```bash
# 1. Copy pack (hoặc trỏ config.yaml: domain_pack: "packs/web-analytics")
# 2. Map event GA4 của dự án. Nếu có GTM container export, sinh draft trước:
#    ./.venv/bin/python packs/web-analytics/ingest_gtm_export.py <export.json>
#    -> review ga4_event_map.draft.yaml, rồi:
cp ga4_event_map.example.yaml ga4_event_map.yaml   # điền theo draft + funnel.md
# 3. Chuẩn bị credentials:
#    - GA4: service account add vào GA4 property (Viewer)
#    - GSC: service account add vào Search Console property
#    export GA4_CREDENTIALS_PATH=/path/sa.json GA4_PROPERTY_ID=123456789
#    export GSC_CREDENTIALS_PATH=/path/sa.json GSC_SITE_URL=sc-domain:example.com
# 4. Chạy ingest:
./.venv/bin/python packs/web-analytics/ingest_ga4_api.py --days 14
./.venv/bin/python packs/web-analytics/ingest_gsc_api.py --days 30
# Index coverage cho top pages (chạy định kỳ, quota thấp):
./.venv/bin/python packs/web-analytics/ingest_gsc_inspect.py --from-gsc --top 50
# Fallback CSV khi cần:
./.venv/bin/python packs/web-analytics/ingest_ga4_csv.py <file.csv>
./.venv/bin/python packs/web-analytics/ingest_gsc_csv.py <file.csv>
```

## Lưu ý bảo mật

- Service account JSON chỉ nằm ngoài repo (env var path); `ga4_event_map.yaml` đã gitignored.
- Scope tối thiểu: `analytics.readonly` (GA4) và `webmasters.readonly` (GSC) - read-only, không ghi ngược lên Google.
- Một số tổ chức cấm gọi API analytics (policy bảo mật mạng) - khi đó dùng đường CSV export.
