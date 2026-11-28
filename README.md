# Product OS

> **Hệ điều hành sản phẩm cho web.** Cài vào repo của bạn trong 5 phút, nó tự
> kết nối GA4 + Search Console + GTM (+ backend qua MCP), xây data mart,
> và cho bạn một AI Product Manager agent tên **Product OS** - biết đọc số,
> phản biện quyết định, và không bao giờ nói "tăng trưởng" mà không có evidence.

Không phải dashboard. Không phải template documentation. Là **vận hành hệ
thống**: tri thức có cấu trúc + dữ liệu thật + quyết định có đối soát.

---

## Vấn đề nó giải quyết

Đội growth/web thường có đủ dữ liệu nhưng thiếu **hệ thống**:

- GA4 có số, GSC có query, backend có đơn hàng - nhưng nằm rải rác 3 nơi,
  không ai biết số nào đúng, số nào là tracking ảo.
- Quyết định SEO/growth được chốt trong meeting, 30 ngày sau không ai nhớ
  baseline là bao nhiêu, kết quả ra sao.
- AI tools trả lời chung chung: "tối ưu content", "cải thiện CVR" - không
  biết funnel của bạn đang kẹt ở bước nào, không có benchmark.

Product OS gom tất cả về **một workspace trong repo của bạn** và đặt một
agent lên trên có kỷ luật: mọi con số phải có nguồn, mọi phân tích theo
What -> So What -> Now What, mọi quyết định phải có hạn review.

## Nó gồm gì

| Thành phần | Vai trò |
|---|---|
| **Data Mart (SQLite)** | Funnel hàng ngày, search demand, commerce orders - một nguồn số liệu duy nhất |
| **Dashboard** (`dashboard.html`) | Mở bằng browser, không cần server: funnel, search, đối soát doanh thu, knowledge health, decisions, RICE |
| **MCP server "Product OS"** | Agent identity - mọi AI agent (Devin, Claude, Cursor) gọi tools đọc/ghi data mart ngay trong session code |
| **CLI `product-os`** | `init` → `setup` → `intake` → `scan` → `ingest` → `dashboard` → `doctor`, cài từ GitHub |
| **Knowledge layer** | Frameworks (JTBD, First Principles, 4 Zones), skills, decision log, evidence contract |
| **AI PM "Klaus"** | Phản biện độc lập, bắt buộc bộ ba Evidence: benchmark + research + experiment |

## Vận hành theo vòng đời: Establishment -> Scan & Action -> Loop

Product OS không phải tool rời rạc - nó là **vòng vận hành** cho web product:

1. **Establishment** (1 lần): `init` -> `intake` -> credentials -> event map -> backfill ingest. Exit khi `dataset_mode=real` và dashboard hết empty state.
2. **Scan & Action** (định kỳ/on-demand): `scan` (technical audit) -> `cwv` (Core Web Vitals) -> `ingest gsc-inspect` (index coverage) -> review theo skills -> `decide` log quyết định có baseline/target.
3. **Loop** (liên tục): ingest theo cadence -> `decide --audit` đối soát hàng tuần -> freshness check -> dashboard refresh -> SSOT review hàng quý. Tín hiệu xấu (coverage FAIL, CWV regression, decision MISSED) tự động quay lại pha 2.

Chi tiết exit criteria và lịch trình từng pha: `00_HARNESS_CORE/OPERATING_LOOP.md`.

## Quickstart - 5 phút

```bash
# 1. Cài tool (một lần)
uv tool install git+https://github.com/vanhien26/product-os.git

# 2. Trong repo dự án web của bạn
cd my-web-app
product-os init        # clone template -> ./product-os/
product-os setup       # venv + deps + init data mart
product-os intake      # cấu hình dự án, sau đó tự scan URL website đã nhập

# Scan lại khi website thay đổi
product-os scan --max-pages 30   # web_scan.md, web_scan.json, web_review.md
product-os review-web           # tạo lại review sau khi ingest GSC
product-os ingest ai-citations-csv /path/to/normalized-citations.csv

# 3. Nạp dữ liệu thật
product-os ingest gtm /path/to/gtm-export.json   # (nếu có GTM) -> event names
export GA4_CREDENTIALS_PATH=... GA4_PROPERTY_ID=...
export GSC_CREDENTIALS_PATH=... GSC_SITE_URL=...
product-os ingest ga4 --days 30
product-os ingest gsc --days 90

# 4. Nhìn kết quả
product-os dashboard    # -> dashboard.html, mở bằng browser
```

Xong. Funnel, search, đối soát doanh thu backend-vs-GA4, decisions, sáng kiến
RICE - tất cả trên một trang.

Scan sau onboarding dùng URL công khai đã nhập, đọc sitemap nếu có và đi theo liên kết nội bộ trong
giới hạn 30 trang và tôn trọng robots.txt. Báo cáo ghi HTTP lỗi, title, meta
description, H1, lang, alt, canonical, noindex và cú pháp JSON-LD kèm URL và hướng sửa.
Đọc `packs/web-analytics/seo_geo_review.md` để đối chiếu kết quả với intent và
dữ liệu GA4/GSC trước khi chọn việc sửa. `reports/web_review.md` nhóm lỗi theo
URL và gợi ý các bước review technical, revamp, content, topical authority,
E-E-A-T và CRO. Đây là
scan HTML/HTTP, chưa đo Core Web Vitals, JavaScript, luồng đăng nhập hoặc toàn bộ
URL không được liên kết từ trang bắt đầu. Dùng `product-os intake --skip-scan` để
hoãn scan, rồi chạy `product-os scan --url https://example.com` khi sẵn sàng.

## Agent "Product OS" qua MCP

Khai báo vào MCP client bất kỳ:

```json
{
  "mcpServers": {
    "product-os": {
      "command": "product-os",
      "args": ["mcp"],
      "env": { "PRODUCT_OS_ROOT": "/path/to/project/product-os" }
    }
  }
}
```

Agent giờ có 10 tools: `product_os_status`, `check_dataset`, `query_funnel`,
`query_funnel_summary`, `query_search`, `query_commerce`, `list_decisions`,
`log_decision`, `get_project_profile`, `search_knowledge`.

Điểm khác biệt: `log_decision` cho phép agent **ghi quyết định kèm hạn review**
ngay trong session - biến mỗi lần làm việc thành decision flywheel.

## Kiến trúc

```
codebase của bạn/
└── product-os/                  <- workspace do `product-os init` tạo
    ├── config.yaml              <- Project Manifest (điền qua intake)
    ├── 07_ANALYTICS/data/       <- SQLite data mart
    ├── packs/web-analytics/     <- GA4/GSC/GTM adapters + event map
    ├── packs/backend-mcp/       <- contract backend/CMS qua MCP
    ├── 00_HARNESS_CORE/         <- contracts, knowledge registry, routing
    ├── 02_FRAMEWORKS/           <- JTBD, First Principles, 4 Zones...
    ├── 08_DECISION_LOG/         <- decision log + initiatives
    └── dashboard.html           <- output của build_dashboard.py
```

**Nguyên tắc thiết kế:** kernel generic - mọi khác biệt domain nằm trong
`config.yaml` + `packs/`. Một workspace chạy được cho mọi dự án web.

## Data sources hỗ trợ

| Nguồn | Vai trò | Ghi chú |
|---|---|---|
| **GA4** | Hành vi web, funnel events | API hoặc CSV export; mỗi dự án 1 service account riêng |
| **GSC** | Organic search, keywords | Domain hoặc URL-prefix property |
| **Bing Webmaster Tools** | AI Performance citations, cited pages, grounding queries | Site đã xác minh; export để nạp dữ liệu |
| **Microsoft Clarity** | AI Visibility citations và AI referral behavior | Project và domain AI Visibility đã xác minh; OAuth qua Clarity MCP |
| **GTM** | Event dictionary SSOT | Export JSON → auto-draft event map |
| **Backend/MCP** | Orders, revenue thật | WooCommerce, Haravan, Sapo, Strapi, custom - đối soát với GA4 |

## Kỷ luật hệ thống (không thương lượng)

- Mọi số liệu phải có điểm quy chiếu - cấm "naked numbers".
- Phân tích theo format **What -> So What -> Now What**.
- `dataset_mode=sample` = dữ liệu giả lập, cấm dùng kết luận kinh doanh.
- Credentials chỉ nhận **đường dẫn file**, không bao giờ commit.
- Quyết định nào cũng có `review_date` - đến hạn phải đối soát.

## Tài liệu

- `ONBOARDING.md` - checklist instantiate đầy đủ (khảo sát codebase, credentials, event map, verify)
- `CODEBASE_MANIFEST.md` - bản đồ toàn cảnh repo
- `00_HARNESS_CORE/FAST_ROUTING_INDEX.md` - agent định tuyến tới đúng SSOT theo intent
- `packs/web-analytics/README.md` - chi tiết web analytics stack
- `packs/backend-mcp/README.md` - contract adapter backend qua MCP

## Yêu cầu

Python >= 3.10. Dependencies tự cài qua `product-os setup` (pyyaml + Google API clients + mcp).

---

*Built for product teams who want an operating system, not another dashboard.*
