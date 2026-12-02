# Google Ads Pack (MCP + API Ingest + Guardrails)

Pack này kết nối **Google Ads** vào Product OS qua 2 kênh:

1. **Google Ads MCP server** (`googleads/google-ads-mcp`, chính thức từ Google) - cho agent query trực tiếp bằng GAQL: pull campaign/ad group performance, khám phá accessible customers, tra field metadata, và một số mutate tools (tạo asset, upload video, quản lý label) có cơ chế propose-and-confirm.
2. **Ingest adapters** - kéo dữ liệu chi tiêu/hiệu suất vào bảng `fact_ads_daily` (source=`google_ads`) để đối soát với doanh thu thật (`fact_commerce_daily`, `fact_funnel_daily`) qua view `v_ads_blended_roas`, tương tự pack `packs/meta-ads/`.

## MCP server là gì và dùng để làm gì

`google-ads-mcp` expose các tool mà agent (Devin/Claude/Cursor) gọi trực tiếp:

| Tool | Namespace | Loại | Tác dụng |
|---|---|---|---|
| `search_search` | `search` | Read | Chạy GAQL query tùy ý trên tài khoản ads (campaign, ad group, keyword, search terms...). |
| `metadata_get_resource_metadata` | `metadata` | Read | Tra field nào query được trên resource nào trước khi viết GAQL. |
| `customers_list_accessible_customers` | `customers` | Read | Liệt kê customer ID mà credential truy cập được (kiểm tra quyền sau khi setup). |
| `assets_create_asset`, `assets_upload_video_asset`, `labels_manage_*` | `assets`, `labels` | Mutate | Tạo asset/label - luôn qua propose-and-confirm, KHÔNG đụng budget/campaign status. |

**Use case chính trong Product OS:** trả lời nhanh câu hỏi ads mà không cần ingest ("campaign X tiêu bao nhiêu tuần này", "top keyword tốn tiền không ra conversion"), và audit cấu trúc tài khoản. Dữ liệu định kỳ để đối soát ROAS vẫn đi qua adapter ingest -> `fact_ads_daily`.

## Cấu hình MCP client (Devin CLI)

Server chạy local qua `stdio` + Application Default Credentials (ADC), pin release PyPI:

```json
// .devin/mcp_config.local.json  (gitignored - chứa path credentials)
{
  "mcpServers": {
    "google-ads-mcp": {
      "command": "uvx",
      "args": ["--from", "google-ads-mcp==0.0.6", "google-ads-mcp"],
      "env": {
        "GOOGLE_APPLICATION_CREDENTIALS": "/path/to/adc.json",
        "GOOGLE_CLOUD_PROJECT": "YOUR_GCP_PROJECT_ID",
        "GOOGLE_ADS_LOGIN_CUSTOMER_ID": "YOUR_MCC_CUSTOMER_ID"
      }
    }
  }
}
```

- `GOOGLE_ADS_LOGIN_CUSTOMER_ID` chỉ cần khi tài khoản ads truy cập qua Manager Account (MCC); truyền per-call cũng được.
- `uvx` tương đương `pipx run`; nếu máy không có `uv` thì cài `pipx` và đổi command/args theo README chính thức.

## Setup credentials (1 lần / người / máy)

1. GCP project riêng, enable **Google Ads API**: https://console.cloud.google.com/apis/library/googleads.googleapis.com
2. OAuth consent screen (External) + OAuth client loại **Desktop app** -> file JSON.
3. Tài khoản Google Ads phải có **API access** (kiểm tra trong Google Ads UI > Admin/Settings > API Center). Không có access thì mọi query đều fail.
4. ADC login:
   ```bash
   gcloud auth application-default login \
     --scopes=https://www.googleapis.com/auth/adwords,https://www.googleapis.com/auth/cloud-platform \
     --client-id-file=/path/to/client_secret.json
   ```
   Ghi lại đường dẫn credentials in ra (`~/.config/gcloud/application_default_credentials.json` nếu không chỉ định).

## Nguyên tắc an toàn bắt buộc

1. **Mặc định read-only cho phân tích.** Server có mutate tools (assets, labels) nhưng KHÔNG cho phép đổi budget, campaign status hay targeting qua pack này. Mọi nhu cầu mutate phải qua quy trình propose -> người dùng duyệt -> `log_decision`.
2. **Không tin conversions_value của Google Ads làm chân lý.** `reported_revenue` trong `fact_ads_daily` chỉ là số platform tự báo (last click). Luôn đối soát `true_blended_roas` với `backend_revenue` trước khi kết luận hiệu quả ads.
3. **Audit trail + guard tool:** mọi quyết định tắt campaign, đổi budget, đổi targeting phải ghi `decision_audit_trail` kèm `review_date`. Trước mọi action mutating gọi MCP tool `check_ads_action_guard` với `platform="google_ads"` - guard đọc `access_mode` trong `data_sources.google_ads` và ngưỡng trong `packs/google-ads/benchmarks.yaml` (cooldown 48h, max 20%/lần sửa).
4. **Credential ngoài repo:** ADC JSON và OAuth client JSON để ngoài repo (ví dụ `~/.config/product-os/credentials/`); config chỉ chứa path, tuyệt đối không commit nội dung.
5. **Telemetry:** server chính thức của Google gắn header telemetry `google-ads-mcp/VERSION` vào API call - đây là hành vi của upstream, không tắt được và không chứa dữ liệu tài khoản.

## Ingest adapters

- **API (khuyến nghị khi đã có ADC):**
  ```bash
  export GOOGLE_ADS_CUSTOMER_ID=123-456-7890        # hoặc config data_sources.google_ads.customer_id
  export GOOGLE_ADS_LOGIN_CUSTOMER_ID=111-222-3333  # chỉ khi đi qua MCC
  product-os ingest google-ads --days 30
  ```
  Adapter gọi GAQL `FROM ad_group` theo ngày, map: campaign -> campaign fields, **ad group -> adset_id/adset_name**, `cost_micros` -> spend, `conversions_value` -> reported_revenue.
- **CSV export (fallback khi chưa có API access):**
  ```bash
  product-os ingest google-ads-csv /path/to/google-ads-export.csv --account-id 123-456-7890
  ```

## Mapping sang fact_ads_daily

| Cột Google Ads | Cột fact_ads_daily |
|---|---|
| segments.date | date |
| customer id | account_id |
| campaign.id / campaign.name | campaign_id / campaign_name |
| ad_group.id / ad_group.name | adset_id / adset_name (vai trò "ad set" của Google Ads) |
| metrics.cost_micros / 1e6 | spend |
| metrics.impressions / clicks | impressions / clicks |
| metrics.conversions | conversions |
| metrics.conversions_value | reported_revenue |
| (Google Ads không có reach metric) | reach = 0 |

`currency` lấy theo `data_sources.ga4.currency`; nếu tài khoản ads dùng currency khác, sửa tay hoặc đối soát lại trước khi so ROAS.
