# ONBOARDING - CHECKLIST INSTANTIATE DỰ ÁN MỚI

> Mô hình phân phối: `uv tool install` package -> `product-os init` tạo
> `.product-os/` (config + data + symlinks tới kernel). File này mô tả flow
> intake sau khi workspace đã tồn tại. Để self-host full template repo,
> dùng `product-os init --repo <git-url>`.

Quy trình chuẩn để biến template này thành Product OS của một dự án cụ thể.
Agent khi nhận yêu cầu "setup dự án mới" phải đi theo checklist này và HỎI người dùng
đủ thông tin - tuyệt đối không tự bịa giá trị.

---

## BƯỚC 0 - INTENT

Xác nhận với người dùng: đây là dự án web dùng GA4/GSC/GTM hay domain khác?
- Web -> dùng pack baseline `src/product_os/kernel/packs/web-analytics`.
- Khác -> tạo pack riêng từ `src/product_os/kernel/_template_pack/` trước.

Đồng thời hỏi **backend/CMS** của dự án: wordpress | woocommerce | strapi |
haravan | sapo | custom | none. Nếu khác `none` -> bật `data_sources.mcp`
trong config và dùng pack `src/product_os/kernel/packs/backend-mcp/` (dữ liệu orders/revenue thật
đối soát với GA4).

Và hỏi **kênh ads** đang chạy: Meta Ads (`src/product_os/kernel/packs/meta-ads/`) và/hoặc Google Ads
(`src/product_os/kernel/packs/google-ads/` - gồm MCP server `google-ads-mcp` cho GAQL query trực tiếp
và adapter ingest -> `fact_ads_daily`). Probe codebase tự detect tag `AW-` /
`googleadservices.com` (Google Ads) và `fbq(` (Meta Pixel) để gợi ý bật nguồn.

## BƯỚC 0.5 - KHẢO SÁT CODEBASE ĐÍCH (bắt buộc khi tích hợp vào repo có sẵn)

Trước khi intake, agent phải quét codebase đích để biết tracking đang ở trạng thái nào.
KHÔNG đoán - phải đọc file thật.

**Checklist quét:**

1. **Tracking đã cài chưa, cài ở đâu:**
   - Tìm snippet: `gtag(`, `googletagmanager.com/gtag`, `googletagmanager.com/gtm.js`,
     `GTM-`, `G-`, `dataLayer` trong thư mục source/layout/public.
   - Ghi nhận file chứa snippet (layout gốc, `index.html`, `_app`, `Head` component...).
2. **Event names thực tế đang fire:**
   - Grep `gtag('event'`, `gtag("event"`, `dataLayer.push` -> liệt kê event name + params.
   - Đối chiếu với GTM container export (nếu có) để biết event nào là key event.
3. **Xung đột tracking:**
   - Có mấy measurement ID / container ID cùng bắn không? Có tag trùng GA4/GTM không?
   - Có filter bot/internal traffic, consent mode v2 không?
4. **Môi trường:** staging/dev có tách GA4 property / GTM environment riêng không?
   Nếu chung production -> cảnh báo nhiễu dữ liệu funnel.
5. **Revenue events:** event nào mang giá trị tiền, đơn vị currency, có gắn feature không.

**Kết quả bước này** đưa vào `ga4_event_map.yaml` (Bước 3) và ghi chú vào config -
không tự suy diễn event names khi chưa thấy trong code hoặc GTM export.

## BƯỚC 1 - CHẠY INTAKE SCRIPT (khuyến nghị)

```bash
./.venv/bin/python src/product_os/kernel/scripts/init_project.py
```

Script hỏi lần lượt 5 nhóm thông tin và điền `config.yaml` (giữ nguyên comments):

| Nhóm | Thông tin cần hỏi người dùng |
|---|---|
| 1. Project Information | Tên dự án, domain nghiệp vụ, mô tả, owner |
| 1a. Website URL | URL công khai bắt đầu bằng https:// hoặc http:// để scan sau intake |
| 2. North Star & Funnel | Tên chỉ số mục tiêu, target, baseline, tên 4 bước funnel, **từ khóa seed cho dim_search_demand** |
| 3. Google Services | GA4 Property ID + **Measurement ID (G-...)** + **timezone** + **currency** + **email service account**, GSC site URL + **property type** (domain/url_prefix) + **email service account**, GTM Container ID + **đường dẫn container export JSON**, **đường dẫn** service account JSON (không phải nội dung) |
| 3a. AI citation | Hỏi GEO có là mục tiêu đo lường không; ghi Bing Webmaster Tools site và trạng thái xác minh, Clarity project ID và trạng thái xác minh AI Visibility domain. Nếu mục tiêu bật mà chưa có nguồn, báo gap. Không yêu cầu token vào repo. |
| 4. Domain Pack + Backend | Xác nhận web hay custom pack; **backend_type** (none/wordpress/woocommerce/strapi/haravan/sapo/custom); nếu có backend -> **MCP server** (command/URL) + **tên env var credentials** |
| 5. Ghi config | Tự động - backup config cũ, validate YAML |

**Lưu ý metadata GA4/GSC:**
- `measurement_id` (G-XXX): dùng verify codebase đang bắn đúng data stream -
sai stream = dữ liệu funnel trộn lẫn hoặc bằng 0.
- `timezone` + `currency`: quyết định daily aggregate và đơn vị cột `revenue_vnd`.
  Nếu currency property khác VND, phải đổi tên/ghi chú đơn vị trong schema instance.
- `property_type` GSC: `sc-domain:` -> `domain`; `https://...` -> `url_prefix`.
  Script tự suy ra từ site_url, người dùng xác nhận lại.

**Nếu chạy non-interactive:** `./.venv/bin/python src/product_os/kernel/scripts/init_project.py --yes`
(dùng default - chỉ phù hợp smoke test, không dùng cho dự án thật).

**Scan sau intake:** Intake tương tác yêu cầu URL website, trừ khi dùng
`--skip-scan`. Sau khi ghi config, script tự quét tối đa 30 trang
từ sitemap và liên kết nội bộ, rồi ghi `reports/web_scan.md` cùng `reports/web_scan.json`.
Chạy lại bằng `product-os scan --max-pages 30`. Scan chỉ đọc HTML/HTTP công khai,
tôn trọng robots.txt. Nếu URL chưa có hoặc website chưa công khai, dùng
`--skip-scan` rồi chạy `product-os scan --url https://example.com` sau.
Scan cũng tạo `reports/web_review.md`; chạy lại `product-os review-web` sau
ingest GSC để bổ sung số liệu tìm kiếm theo URL khi dữ liệu có sẵn.
Nếu có Bing AI Performance hoặc Clarity AI Visibility, xem
`src/product_os/kernel/packs/web-analytics/ai_citations.md` để chuẩn hóa export và nạp citation.

## BƯỚC 2 - CREDENTIALS (NGƯỜI DÙNG TỰ LÀM)

Agent chỉ cần biết **đường dẫn file** - tuyệt đối không yêu cầu dán nội dung JSON,
không đọc file credentials, không commit vào repo.

**Nguyên tắc Service Account (bắt buộc):**
- **Mỗi dự án một Service Account riêng** - không share SA giữa các dự án.
  Lý do: thu hồi/quyền truy cập của dự án này không ảnh hưởng dự án khác,
  audit trail rõ ràng theo SA email.
- **Agent BẮT BUỘC phải hỏi** đường dẫn file credentials khi onboard -
  không tự ý tìm trong `~/.config`, home dir, hay đoán path.
- Ghi nhận **email SA** vào `config.yaml > data_sources.*.service_account_email`
  để audit biết dự án đang dùng danh tính nào trên Google Cloud.

Người dùng cần chuẩn bị:
Chi tiết từng API (steps tạo SA, scope, quota, lỗi thường gặp): xem
`src/product_os/kernel/00_HARNESS_CORE/API_SETUP_GUIDE.md`. Tóm tắt:
1. Service account JSON trên Google Cloud **của riêng dự án đó**, add vào:
   - GA4 property với vai trò **Viewer**
   - GSC property với vai trò **Full** hoặc **Restricted**
2. Đặt file JSON NGOÀI repo (ví dụ `~/.config/product-os/credentials/`).
3. Export env vars trong shell trước khi ingest:

```bash
export GA4_PROPERTY_ID=<so_property>
export GA4_CREDENTIALS_PATH=/path/to/sa-ga4.json
export GSC_SITE_URL=sc-domain:example.com   # hoặc https://example.com/
export GSC_CREDENTIALS_PATH=/path/to/sa-gsc.json
export GTM_CONTAINER_ID=GTM-XXXXXX           # tham chiếu, không bắt buộc cho ingest
# Nếu có backend qua MCP:
export <MCP_CREDENTIALS_ENV>=<token>        # vd: HARAVAN_ACCESS_TOKEN=...
```

Với backend/MCP: agent phải hỏi user **MCP server command/URL** và **cách cấp
credentials** (token env var, config file, OAuth...). Chi tiết contract adapter
xem `src/product_os/kernel/packs/backend-mcp/README.md`.

Với Google Ads: credentials là **ADC (Application Default Credentials)** qua
`gcloud auth application-default login` với scope `adwords` - người dùng tự
chạy trên máy của họ, agent chỉ cần đường dẫn file JSON trong
`GOOGLE_APPLICATION_CREDENTIALS` và Customer ID trong config. Chi tiết setup
(GCP project, enable Google Ads API, API access level, OAuth client) xem
`src/product_os/kernel/packs/google-ads/README.md`.

## BƯỚC 3 - EVENT MAP (GA4) + FEATURES + SEARCH DEMAND

```bash
# init_project.py đã copy sẵn mẫu; giờ điền event thật:
# src/product_os/kernel/packs/web-analytics/ga4_event_map.yaml
```

**Nguồn event names (theo thứ tự ưu tiên, không đoán):**
1. GTM container export (`gtm.export_path` trong config) - SSOT định nghĩa tag/trigger.
   Chạy `./.venv/bin/python src/product_os/kernel/packs/web-analytics/ingest_gtm_export.py` để sinh
   `ga4_event_map.draft.yaml` gợi ý event names + measurement IDs, rồi review.
2. Kết quả grep codebase ở Bước 0.5 (`gtag('event'`, `dataLayer.push`).
3. GA4 > Reports > Realtime/Events để xác nhận event đang thực sự fire.

Với mỗi feature/funnel cần map:
- `visits` -> metric chuẩn (`sessions`, `screenPageViews`...)
- `engagements` -> metric hoặc event tương tác chính
- `conversions` -> key event chính (sign_up, lead_submit...)
- `value_events` -> event giá trị (purchase, subscription...)

**Khai báo features:** mỗi feature trong event map cần `feature_id`, `feature_name`,
`category`, `zone`, `status` - ingest sẽ ghi vào `dim_features`. Danh sách feature
lấy từ Bước 0.5 + North Star funnel, không bịa.

**Seed dim_search_demand:** nếu `search_demand_keywords` trong config có giá trị,
seed vào `dim_search_demand` (keyword, feature_id liên quan, intent
informational/navigational/transactional/commercial). monthly_search_volume và
target_rank có thể để 0/1 nếu chưa có data, cập nhật sau bằng keyword tool.

## BƯỚC 4 - CHIẾN LƯỢC & TRI THỨC

1. Copy `src/product_os/kernel/01_STRATEGIC_PLAN/STRATEGY_TEMPLATE.md` -> `STRATEGY_<NAM>.md`, điền OKR thật.
2. Điền `src/product_os/kernel/08_DECISION_LOG/incubator_backlog.md` các ý tưởng đầu tiên.
3. Đăng ký nguồn tri thức vào `src/product_os/kernel/00_HARNESS_CORE/knowledge_registry.yaml`.
4. (Tùy chọn) Tạo domain pack riêng nếu domain đủ lớn.

## BƯỚC 5 - VERIFY

```bash
./src/product_os/kernel/scripts/verify.sh
./.venv/bin/python src/product_os/kernel/scripts/query_analytics.py --check-dataset   # kỳ vọng: empty
./.venv/bin/python src/product_os/kernel/packs/web-analytics/ingest_ga4_api.py --days 7   # thử ingest
./.venv/bin/python src/product_os/kernel/packs/web-analytics/ingest_gsc_api.py --days 30
./src/product_os/kernel/scripts/verify.sh                                             # verify lại
```

## BƯỚC 6 - DASHBOARD & ĐỊNH KỲ

```bash
./.venv/bin/python src/product_os/kernel/scripts/build_dashboard.py   # sinh dashboard.html - mở bằng browser
```

- Dashboard self-contained (không CDN/server): funnel, GSC, commerce đối soát,
  knowledge health, decisions, RICE, event map, pipeline config.
- Chạy lại sau mỗi lần ingest hoặc cập nhật config/decision.

- Ingest định kỳ (khuyến nghị hàng ngày cho GA4, hàng tuần cho GSC) theo
  `ingest.cadence` trong config.yaml.
- `./src/product_os/kernel/scripts/verify.sh` sau mọi thay đổi src/product_os/kernel/scripts/schema.
- `src/product_os/kernel/scripts/track_decisions.py --audit` hàng tuần đối soát quyết định đến hạn.

---

## BƯỚC 7 - LUỒNG XỬ LÝ KHI CÓ YÊU CẦU TÍCH HỢP NGUỒN/MCP MỚI

Khi người dùng yêu cầu "tích hợp <nền tảng>" (Google Ads, TikTok Ads, backend CMS,
analytics mới...), agent KHÔNG tự ý setup credentials hay chạy dữ liệu thật.
Agent làm theo flow chuẩn sau, hỏi đủ thông tin trước khi triển khai:

### 7.1 - Xác định loại tích hợp

| Loại | Dấu hiệu | Đi tiếp |
|---|---|---|
| Ads platform | spend/impressions/conversions -> `fact_ads_daily` | Mục 7.2, pack `src/product_os/kernel/packs/<ads>/` |
| Backend/CMS commerce | orders/revenue -> `fact_commerce_daily` | `src/product_os/kernel/packs/backend-mcp/` |
| Analytics mới | funnel/search events -> `fact_funnel_daily`/`fact_search_daily` | pack mới theo `src/product_os/kernel/_template_pack/` |
| MCP server nói chung | agent cần tool call trực tiếp, không cần ingest | `.devin/mcp_config.local.json` + pack README mô tả tools |

### 7.2 - Tra cứu pack đã có chưa

- Tra `src/product_os/kernel/00_HARNESS_CORE/FAST_ROUTING_INDEX.md` trước. Pack đã tồn tại (vd:
  `src/product_os/kernel/packs/google-ads/`, `src/product_os/kernel/packs/meta-ads/`) -> chỉ cần điền config + credentials,
  không viết lại adapter.
- Chưa có -> tạo pack mới theo đúng pattern: `src/product_os/kernel/packs/<ten>/README.md` (mục đích,
  bảng tools, guardrails an toàn, setup credentials) + adapter ingest nếu cần.

### 7.3 - Hỏi credentials (người dùng tự làm, agent không đụng secret)

- Agent chỉ hỏi **đường dẫn file** hoặc **tên env var**, tuyệt đối không yêu cầu
  dán nội dung token/JSON.
- Credentials luôn để NGOÀI repo; `.devin/mcp_config.local.json` và file env đã
  được gitignore - kiểm tra lại trước khi ghi config.
- Với Google Ads: credentials là ADC (`gcloud auth application-default login`
  scope `adwords`), user tự chạy trên máy mình; agent chỉ cần project ID +
  Customer ID.

### 7.4 - Checklist wire vào hệ thống (bắt buộc đủ các điểm)

1. `config.yaml` -> block `data_sources.<ten_nguon>` mới.
2. `src/product_os/cli.py` -> thêm key vào `INGEST_SCRIPTS` (+ tuple CSV args
   nếu có adapter CSV).
3. `src/product_os/kernel/scripts/workflow.py` -> thêm vào `SOURCES` để health check nhận diện.
4. `src/product_os/mcp_server.py` -> thêm tên nguồn vào `get_project_profile`.
5. `src/product_os/kernel/packs/web-analytics/_ingest_common.py` -> whitelist `mark_source_real` nếu
   nguồn ghi meta key mới.
6. `src/product_os/kernel/scripts/probe_host_repo.py` -> thêm regex detect tag/SDK nếu muốn intake
   tự gợi ý bật nguồn.
7. `src/product_os/kernel/scripts/init_project.py` -> thêm câu hỏi advanced + token map nếu nguồn
   thuộc diện onboarding chuẩn.
8. `.devin/mcp_config.local.json` -> khai báo MCP server (nếu có) với env trỏ
   credentials; file này gitignored.
9. `src/product_os/kernel/00_HARNESS_CORE/FAST_ROUTING_INDEX.md` + file này -> đăng ký route để agent
   sau tra được.

### 7.5 - Verify trước khi bàn giao

```bash
./.venv/bin/python -m py_compile <các file mới/sửa>
./src/product_os/kernel/scripts/verify.sh
./.venv/bin/python src/product_os/kernel/scripts/check_contracts.py   # routing index paths phải tồn tại
# Test ingest bằng file CSV mẫu -> đọc lại DB -> XÓA dữ liệu test, trả DB về trạng thái cũ
```

### 7.6 - Ranh giới

- Access mode mặc định `read_only`. Mọi mutate (đổi budget, targeting, status)
  phải qua guardrail: propose -> người dùng duyệt -> `log_decision` -> audit log.
- Không kết luận hiệu quả ads từ số platform tự báo; luôn đối soát
  `v_ads_blended_roas` với doanh thu backend trước khi đề xuất hành động.
- Ví dụ đã làm mẫu: tích hợp Google Ads theo flow này tại `src/product_os/kernel/packs/google-ads/`
  (README + 2 adapter + wire đầy đủ 9 điểm) - đọc README đó trước khi tích hợp
  nền tảng ads mới.
