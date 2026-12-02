# API SETUP GUIDE - PRODUCT_OS

> Version: 1.0 | Cập nhật: 2026-12-01 | Vai trò: Hướng dẫn cài đặt credentials cho từng API mà
> product_os sử dụng. Bổ sung cho `ONBOARDING.md` (quy trình tổng thể) -
> file này là chi tiết kỹ thuật per-API.
>
> Nguyên tắc bắt buộc (theo `AGENT_SAFETY_CONTRACT.yaml`):
> - Mỗi dự án một Service Account riêng, không share giữa các dự án.
> - Agent PHẢI hỏi user đường dẫn credentials - cấm tự tìm trong home dir.
> - File JSON credentials và export files nằm NGOÀI repo (gitignored).
> - Config chỉ lưu đường dẫn qua env var + email SA để audit, không lưu secret.

---

## 0. BẢNG TỔNG QUAN

| API | Dùng cho | Script | Credential | Scope |
|---|---|---|---|---|
| GA4 Data API | Funnel, events, revenue vào fact tables | `ingest_ga4_api.py` | Service Account JSON | `analytics.readonly` |
| GSC Search Analytics API | Clicks/impressions/CTR/position | `ingest_gsc_api.py` | Service Account JSON | `webmasters.readonly` |
| GSC URL Inspection API | Index coverage verdict per URL | `ingest_gsc_inspect.py` | Service Account JSON | `webmasters.readonly` |
| PageSpeed Insights API | Core Web Vitals (planned) | chưa có | API key (optional) | không cần OAuth |
| GTM | Event names draft | `ingest_gtm_export.py` | Export JSON thủ công | không có API |
| Bing AI Performance | AI citations | `ingest_ai_citations_csv.py` | Export CSV thủ công | không có API |
| Backend MCP | Commerce data | adapter per-backend | Token/API key per vendor | theo vendor |
| Google Ads API | Spend/conversions -> fact_ads_daily | `ingest_google_ads_api.py` | ADC (OAuth user/SA) | `adwords` |
| google-ads-mcp | GAQL query trực tiếp cho agent | MCP server (stdio) | ADC JSON path | `adwords` |

---

## 1. GOOGLE ANALYTICS 4 DATA API

**Mục đích:** nạp funnel metrics + events + revenue vào `analytics.sqlite`.

**Cơ chế:** Service Account JSON -> OAuth2 -> `analytics.readonly` scope.

### Setup steps

1. Google Cloud Console: tạo project riêng cho dự án (hoặc dùng chung
   project nhưng SA riêng - khuyến nghị project riêng để quota sạch).
2. Enable **Google Analytics Data API** (APIs & Services > Library).
3. IAM & Admin > Service Accounts > Create:
   - Name: `product-os-<project-slug>`
   - Không cần role GCP nào (GA4 dùng quyền riêng, không phải IAM).
4. Keys > Add Key > JSON -> tải file, đặt ngoài repo, vd
   `~/.config/product-os/credentials/<project>-ga4.json`.
5. GA4 Admin > Property Access Management > Add user:
   - Email SA, role **Viewer** (đủ cho readonly).
   - Verify: property access có thể mất vài phút để propagate.
6. Lấy Property ID: GA4 Admin > Property Settings > "PROPERTY ID"
   (dạng `123456789`, khác với Measurement ID `G-XXX`).

### Config

```yaml
ga4:
  credentials_env: "GA4_CREDENTIALS_PATH"
  service_account_email: "product-os-x@project.iam.gserviceaccount.com"
  property_id: "123456789"        # nếu script cần
  measurement_id: "G-XXXXXXXXXX"  # verify đúng data stream
  timezone: "Asia/Ho_Chi_Minh"
  currency: "VND"
```

Env var khi chạy: `export GA4_CREDENTIALS_PATH=~/.config/product-os/credentials/x-ga4.json`

### Verify

```bash
./.venv/bin/python packs/web-analytics/ingest_ga4_api.py --help
# sau khi config xong:
./.venv/bin/python packs/web-analytics/ingest_ga4_api.py --days 7
```

### Quota & limits
  - GA4 Data API: ~10 concurrent requests/property, quota tokens theo
    project. Ingest daily + backfill 30-90 ngày nằm trong giới hạn thoải mái.
  - Sampling: report lớn có thể bị sampled - script ghi `dataset_mode` để
    phát hiện, xem `_ingest_common.py`.

### Lỗi thường gặp
  - `403 User does not have sufficient permissions`: SA chưa add vào GA4
    property hoặc sai Property ID.
  - `404 Property not found`: property_id sai hoặc SA ở nhầm property.
  - Token hết hạn giữa chừng: script tự refresh; nếu lỗi persistent,
    kiểm tra file JSON còn nguyên không.

---

## 2. GOOGLE SEARCH CONSOLE API

**Mục đích:** nạp clicks/impressions/CTR/position vào `fact_search_daily`;
tương lai URL Inspection cho index coverage.

**Cơ chế:** cùng Service Account flow, scope `webmasters.readonly`.

### Setup steps

1. Cùng GCP project với GA4 được (enable **Google Search Console API**).
2. Service Account riêng cho GSC (hoặc tái dùng SA GA4 nếu cùng project -
   nhưng khuyến nghị SA riêng để audit quyền độc lập).
3. GSC > Settings > Users and permissions > Add user:
   - Email SA, permission **Full** hoặc **Restricted** (đủ cho
     searchanalytics.query; URL Inspection cần quyền xem property).
   - Với domain property `sc-domain:example.com`: phải verify domain
     trước (DNS TXT), SA chỉ cần add user sau khi verify.
4. `GSC_SITE_URL` dạng `sc-domain:example.com` hoặc `https://example.com/`.

### Config

```yaml
gsc:
  credentials_env: "GSC_CREDENTIALS_PATH"
  service_account_email: "product-os-x-gsc@project.iam.gserviceaccount.com"
  site_url: "sc-domain:example.com"   # hoặc https://...
  property_type: "domain"             # domain | url_prefix
```

### Verify

```bash
export GSC_CREDENTIALS_PATH=~/.config/product-os/credentials/x-gsc.json
export GSC_SITE_URL="sc-domain:example.com"
./.venv/bin/python packs/web-analytics/ingest_gsc_api.py --days 28
```

### Quota & limits
  - searchanalytics.query: ~1200 req/min/project - thoải mái.
  - Data delay: GSC data trễ 2-3 ngày; ingest `--days` nên overlap
    3 ngày để bắt dữ liệu muộn.
  - Giới hạn rows: API trả tối đa 50k rows/query - phân trang đã xử lý
    trong script.

### URL Inspection API
  - Script: `packs/web-analytics/ingest_gsc_inspect.py` -> bảng
    `fact_index_daily` (verdict, coverage_state, indexing_state,
    google_canonical, last_crawl_time).
  - Quota thấp (~2000 req/ngày/property) - chỉ inspect top pages GSC,
    trang mới publish, URL nghi ngờ. KHÔNG crawl toàn Website.
  - Input: `--from-gsc --top N` | `--from-scan` | `--url` | `--file`.
  - Output meta: `index_dataset_mode='real'`, `index_last_run`.

---

## 3. GTM - KHÔNG CÓ API TRONG SCOPE HIỆN TẠI

**Mục đích:** lấy event names thật thay vì grep codebase.

**Cách lấy export:**
1. GTM web UI > Admin > Export Container > JSON.
2. Lưu file NGOÀI repo, vd `~/Downloads/gtm-export-YYYYMMDD.json`.
3. Chạy: `./.venv/bin/python packs/web-analytics/ingest_gtm_export.py <path>`
   hoặc set `data_sources.gtm.export_path` trong config.

**Nếu muốn auto-pull (chưa implement):** GTM API cần scope
`tagmanager.edit.containers`/`readonly` + SA được add vào GTM account.
Chi phí setup cao hơn giá trị mang lại - export thủ công mỗi lần release
là đủ cho draft event map.

---

## 4. PAGE SPEED INSIGHTS API + CRUX API (PLANNED - check_cwv.py)

**Mục đích:** LCP/INP/CLS cho CWV gates (LCP<2.5s, INP<200ms, CLS<0.1).

**Pricing:** FREE - không billing account, không per-call charge.
Quota ~25.000 req/ngày + ~400 req/100 giây per GCP project
(số liệu từ engineer Google trên Lighthouse GitHub 2022 - kiểm tra lại
trong console > Quotas vì Google không còn public figure chính thức).

**Setup:**
1. GCP project > Enable **PageSpeed Insights API**.
2. Credentials > Create API Key -> copy key.
3. **Bắt buộc restrict key**: API restrictions > chỉ PageSpeed Insights API.
   API key lộ có thể bị abuse gọi API billable khác trong cùng project.
4. Env `PSI_API_KEY` - key không nhạy cảm như SA nhưng vẫn giữ ngoài repo.

**Quan trọng - keyless đã chết:** docs cũ nói key optional, nhưng từ ~9/2026
keyless request trả 429 (anonymous quota dùng chung đã hết). Luôn dùng key.

**Thay đổi roadmap Google:** Google sẽ discontinue CrUX field data khỏi
PSI API, khuyến nghị dùng **CrUX API** / **CrUX History API** riêng cho
field data. Thiết kế `check_cwv.py` 2 lớp:
1. PSI API - Lighthouse lab data (scores + audits chi tiết per URL)
2. CrUX API - field data thật của user (28 ngày rolling, theo origin/URL)

**Lưu ý thiết kế:**
- Lab data (Lighthouse) chỉ phản ánh 1 lần chạy - nhiễu cao, dùng để debug.
- Field data (CrUX) mới là "CWV thật" - nhưng cần đủ traffic mẫu;
  trang mới/ít traffic sẽ không có CrUX data -> fallback lab + ghi chú.
- 1 request = 1 URL × 1 device (mobile/desktop tính riêng).
- Xử lý 429 explicit: quota hết thì skip + ghi warning, không crash ingest.

---

## 5. BACKEND MCP - TOKEN THEO VENDOR

Mỗi backend_type có cơ chế auth riêng. Contract chung:
`packs/backend-mcp/README.md`.

| backend_type | Auth | Env var gợi ý |
|---|---|---|
| haravan | Access token per shop | `HARAVAN_ACCESS_TOKEN` |
| sapo | Access token per shop | `SAPO_ACCESS_TOKEN` |
| woocommerce | Consumer key/secret (WooCommerce REST) | `WC_CONSUMER_KEY`, `WC_CONSUMER_SECRET` |
| wordpress | Application password | `WP_APP_PASSWORD` |
| strapi | API token (Strapi v4) | `STRAPI_API_TOKEN` |
| custom | tùy server | theo doc server |

Quy tắc chung:
- Token scope **read-only** nếu vendor hỗ trợ.
- Lưu token trong secret manager/env của máy chạy ingest, KHÔNG trong repo.
- Config chỉ ghi `credentials_env` = tên env var, không ghi giá trị.

---

## 6. AI CITATIONS - EXPORT THỦ CÔNG

- **Bing AI Performance**: Bing Webmaster Tools > AI Performance > export
  CSV -> `data_sources.ai_citations.bing_ai_performance_export_path`.
- **Clarity AI visibility**: Microsoft Clarity có báo cáo AI citations -
  export tương tự.
- Không có API công khai ổn định cho 2 nguồn này tại thời điểm viết
  (2/2026) - re-check trước khi build automation.

---

## 7. GOOGLE ADS API + GOOGLE-ADS-MCP

Khác GA4/GSC (Service Account thuần), Google Ads bắt buộc **OAuth credential có
scope `adwords`** + tài khoản ads phải có **API access level** trong Google Ads UI.

### Setup steps

1. GCP project riêng -> enable **Google Ads API**
   (https://console.cloud.google.com/apis/library/googleads.googleapis.com).
2. Google Ads UI > Admin/Settings > **API Center**: xác nhận account có access
   (Basic access trở lên). Không có -> mọi call trả `USER_PERMISSION_DENIED`.
3. OAuth consent screen (External) + OAuth client loại **Desktop app** -> JSON.
4. ADC login (user tự chạy, agent không thực hiện):
   ```bash
   gcloud auth application-default login \
     --scopes=https://www.googleapis.com/auth/adwords,https://www.googleapis.com/auth/cloud-platform \
     --client-id-file=/path/to/client_secret.json
   ```
5. Service account thay thế: `GOOGLE_APPLICATION_CREDENTIALS=/path/to/sa.json`
   (SA phải được add vào Google Ads account hoặc dùng domain-wide delegation).

### Config

- Env: `GOOGLE_ADS_CUSTOMER_ID` (bắt buộc), `GOOGLE_ADS_LOGIN_CUSTOMER_ID`
  (chỉ khi đi qua MCC), `GOOGLE_APPLICATION_CREDENTIALS` (path ADC JSON),
  `GOOGLE_ADS_API_VERSION` (mặc định `v26`, bump khi version cũ sunset).
- Developer token đã sunset 9/2026 - không còn cần.
- MCP server local: `uvx --from google-ads-mcp==0.0.6 google-ads-mcp`, config
  mẫu trong `packs/google-ads/README.md` (`.devin/mcp_config.local.json`, gitignored).

### Verify

```bash
product-os ingest google-ads --days 7
# hoặc MCP: gọi customers_list_accessible_customers -> phải thấy customer ID
```

### Lỗi thường gặp

- `USER_PERMISSION_DENIED` / `CUSTOMER_NOT_ENABLED`: thiếu API access trong
  Google Ads UI hoặc sai customer_id.
- `DEVELOPER_TOKEN_NOT_APPROVED`: chỉ gặp trên version cũ trước sunset;
  upgrade `GOOGLE_ADS_API_VERSION`.
- `login-customer-id` thiếu khi truy cập qua MCC -> `USER_PERMISSION_DENIED`.

---

## 8. CHECKLIST KHI THÊM API MỚI

Trước khi viết adapter cho một API/data source mới:

1. **Định nghĩa dataset_mode**: real hay sample? Ghi meta key
   `<source>_dataset_mode` để `check_dataset` phát hiện.
2. **Idempotent theo date range**: chạy lại cùng range không tạo duplicate
   (dùng `INSERT OR REPLACE` theo PK).
3. **Ghi freshness**: `knowledge_freshness`/`data_source_meta` cập nhật
   `last_ingest_at` để phát hiện stale.
4. **Credentials**: env var + ask-user rule, không hardcode.
5. **Error boundary**: API fail không làm sập ingest khác; log rõ HTTP
   status + endpoint để debug.
6. **Cập nhật file này**: thêm dòng vào bảng mục 0 + section chi tiết.
