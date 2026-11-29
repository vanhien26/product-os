# Product OS

[![Python](https://img.shields.io/badge/python-%E2%89%A53.10-blue)](pyproject.toml)
[![MCP](https://img.shields.io/badge/MCP-11%20tools-6f42c1)](#agent-product-os-qua-mcp)
[![Verify](https://img.shields.io/badge/verify-14%20checks-brightgreen)](scripts/verify.sh)

![Product OS Architecture](assets/product-os-overview.jpg)

> **Embedded AI Product Manager Agent cho Setup & Execution.** Cài vào bất kỳ repo dự án nào trong 5 phút, Product OS tự nhận diện stack (`probe`), thiết lập Data Mart hợp nhất (GA4, Search Console, GTM, Meta Ads, Backend qua MCP), và vận hành cùng bạn như một trợ lý thực thi có kỷ luật: mọi con số phải có nguồn, mọi quyết định phải có hạn đối soát.

Không phải dashboard tĩnh. Không phải bộ tài liệu lý thuyết. Đây là **hệ điều hành sản phẩm nhúng thẳng vào codebase**: tri thức có cấu trúc + dữ liệu thật + vòng lặp thực thi khép kín.

---

## Vấn đề nó giải quyết

Khi phát triển sản phẩm hoặc tăng trưởng web/app, dữ liệu và quyết định thường bị đứt gãy:

- **Dữ liệu nằm rải rác nhiều nơi:** GA4 có traffic, GSC có từ khóa, Meta Ads báo ROAS cao, Backend có đơn hàng thật nhưng không ai đối soát chéo để phát hiện tracking ảo.
- **Setup đo lường thủ công tốn thời gian:** Mỗi lần gắn vào một repo mới lại phải tự dò codebase xem đang dùng framework gì, đã gắn SDK nào, thiếu event nào.
- **AI chat trả lời chung chung:** Hỏi AI về tăng trưởng thường nhận được lời khuyên sáo rỗng vì AI không thấy phễu thật, không có baseline và không nhớ các quyết định đã chốt tuần trước.

Product OS gom tất cả về thư mục `./product-os/` ngay trong repo của bạn và đặt một **Agent Kernel** có kỷ luật lên trên: phân tích theo `What -> So What -> Now What`, cấm số liệu trần trụi, và ép mọi thay đổi phải qua sổ cái `decision_audit_trail`.

---

## Thành phần cốt lõi

| Thành phần | Vai trò |
|---|---|
| **Host Probe (`product-os probe`)** | Quét repo chủ để nhận diện framework (Next.js, React, Python, Flutter, WordPress...), phát hiện SDK đo lường sẵn có và gợi ý `domain_pack` |
| **Data Mart (`07_ANALYTICS/schema.sql`)** | SQLite cục bộ hợp nhất funnel, search, index coverage, AI citations, Meta Ads spend và backend commerce |
| **MCP Server (`product-os mcp`)** | Expose 11 tools cho AI coding agents (Antigravity, Claude, Cursor, Devin) truy vấn số liệu và ghi quyết định ngay trong phiên code |
| **CLI (`product-os`)** | Điều phối trọn vòng đời: `init` -> `setup` -> `probe` -> `intake` -> `scan` -> `ingest` -> `loop` -> `dashboard` -> `verify` |
| **AI PM "Klaus"** | Vai trò phản biện độc lập, từ chối tính năng thừa, bắt buộc bộ ba Evidence (Product Benchmark, Research/Paper, Incubator Idea) |
| **Dashboard (`dashboard.html`)** | Báo cáo HTML tĩnh mở thẳng trên trình duyệt: phễu chuyển đổi, search, đối soát doanh thu, decisions, RICE |

---

## Vòng đời vận hành: Establishment -> Scan & Action -> Loop

```mermaid
flowchart LR
    subgraph EST["1. ESTABLISHMENT - Setup"]
        A["init -> setup -> probe"] --> B["intake + seed dim_features"]
        B --> C["Credentials & Event map"]
        C --> D["Backfill ingest<br/>dataset_mode=real"]
    end

    subgraph SA["2. SCAN & ACTION - Execution"]
        E["scan · cwv · gsc-inspect"] --> F["review-web + skills"]
        F --> G["query · query_ads · prioritize"]
        G --> H["decide<br/>log + baseline/target"]
    end

    subgraph LOOP["3. LOOP - Audit liên tục"]
        I["ingest theo cadence"] --> J["decide --audit"]
        J --> K["loop.py<br/>evaluate_signals"]
        K --> L["dashboard + freshness"]
    end

    D --> E
    H --> I
    L -->|"tín hiệu xấu:<br/>coverage FAIL · CWV poor ·<br/>decision MISSED"| E
```

1. **Establishment (Setup 1 lần):** `init` -> `setup` -> `probe` (nhận diện stack & SDK) -> `intake` (điền `config.yaml` và tự động seed `dim_features`) -> nạp dữ liệu lịch sử để `dataset_mode=real`.
2. **Scan & Action (Execution định kỳ/on-demand):** Quét lỗi kỹ thuật (`scan`, `cwv`), kiểm tra index (`ingest gsc-inspect`), đối soát phễu và chi tiêu quảng cáo (`query`, `query_ads`), xếp hạng RICE và ghi nhận quyết định (`decide`).
3. **Loop (Vận hành liên tục):** `product-os loop` tự chạy chu kỳ ingest -> audit -> kiểm tra tín hiệu -> dựng lại dashboard. Khi có chỉ số tụt hoặc quyết định `MISSED`, hệ thống báo tín hiệu quay lại Pha 2.

Chi tiết exit criteria từng pha: [00_HARNESS_CORE/OPERATING_LOOP.md](00_HARNESS_CORE/OPERATING_LOOP.md).

---

## Quickstart trong 5 phút

```bash
# 1. Cài CLI (chạy một lần trên máy)
uv tool install git+https://github.com/vanhien26/product-os.git

# 2. Gắn vào repo dự án của bạn
cd my-project
product-os init                 # clone template -> ./product-os/
product-os setup                # tạo .venv + cài deps + khởi tạo Data Mart
product-os probe                # quét repo chủ, nhận diện framework & SDK đo lường
product-os intake               # điền config.yaml, seed dim_features, quét URL công khai

# 3. Nạp dữ liệu thật (chọn nguồn bạn đang dùng)
product-os ingest gtm /path/to/gtm-export.json
product-os ingest ga4 --days 30
product-os ingest gsc --days 90
product-os ingest meta-ads-csv /path/to/meta-ads-export.csv   # hoặc meta-ads --days 30

# 4. Kiểm tra và xem kết quả
product-os verify               # chạy 14 kiểm tra khói + unit tests
product-os dashboard            # xuất dashboard.html mở trực tiếp bằng trình duyệt
```

---

## Agent "Product OS" qua MCP

Khai báo vào cấu hình MCP của AI client (Antigravity, Cursor, Claude...):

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

MCP server cung cấp **11 tools**:
`product_os_status`, `check_dataset`, `query_funnel`, `query_funnel_summary`, `query_search`, `query_commerce`, `query_ads`, `list_decisions`, `log_decision`, `get_project_profile`, `search_knowledge`.

---

## Kiến trúc hệ thống

```mermaid
flowchart TB
    subgraph EXT["Nguồn dữ liệu & Kênh Execution"]
        GA4["GA4 Data API"]
        GSC["GSC API<br/>searchanalytics + urlInspection"]
        GTM["GTM export JSON"]
        META["Meta Marketing API / CSV"]
        BE["Backend/CMS qua MCP<br/>WooCommerce · Haravan · Sapo · Strapi"]
        PSI["PageSpeed Insights"]
    end

    subgraph WS["product-os/ - Embedded Workspace"]
        CFG["config.yaml + dim_features"]
        subgraph ING["Adapters (packs/)"]
            A1["web-analytics<br/>GA4 · GSC · GTM · AI Citations"]
            A2["meta-ads<br/>Insights API · CSV"]
            A3["backend-mcp<br/>Orders & Revenue thật"]
        end
        DB[("analytics.sqlite<br/>Data Mart + v_ads_blended_roas")]
        subgraph AG["Agent Surface"]
            CLI["CLI (probe · intake · loop · verify)"]
            MCP["MCP Server (11 tools)"]
            SK[".agents/skills + Klaus PM"]
        end
        KNOW["00_HARNESS_CORE<br/>Contracts · SSOT · Fast Routing"]
        DASH["dashboard.html + reports/"]
    end

    GA4 & GSC & GTM --> A1
    META --> A2
    BE --> A3
    PSI -->|"check_cwv.py"| DASH
    A1 & A2 & A3 --> DB
    CLI --> DB
    MCP --> DB
    SK --> KNOW
    DB --> DASH
    KNOW --> MCP
```

---

## Nguồn dữ liệu hỗ trợ

| Nguồn | Vai trò | Ghi chú |
|---|---|---|
| **GA4** | Hành vi web, funnel events | API hoặc CSV export; mỗi dự án dùng 1 Service Account riêng |
| **GSC** | Organic search, keywords, index coverage | Domain hoặc URL-prefix property |
| **Meta Ads** | Chi tiêu quảng cáo, impressions, clicks, Pixel ROAS | Read-only Insights API (`META_ACCESS_TOKEN`) hoặc CSV; đối soát True Blended ROAS qua `v_ads_blended_roas` |
| **Bing Webmaster Tools** | AI Performance citations, grounding queries | Site đã xác minh; nạp qua CSV |
| **Microsoft Clarity** | AI Visibility citations & hành vi người dùng | Xác minh domain; kết nối OAuth qua Clarity MCP |
| **GTM** | Event dictionary SSOT | Export JSON để gợi ý `ga4_event_map.yaml` |
| **Backend/MCP** | Đơn hàng & doanh thu thực tế | WooCommerce, Haravan, Sapo, Strapi - dùng đối soát GA4 và Meta Ads |

---

## Kỷ luật hệ thống

- Mọi số liệu phải có điểm quy chiếu (Target, Baseline, Benchmark) - cấm số liệu trần trụi.
- Phân tích theo cấu trúc 3 tầng: **What -> So What -> Now What**.
- `dataset_mode=sample` là dữ liệu giả lập, cấm dùng để ra quyết định kinh doanh.
- Credentials chỉ lưu **đường dẫn file** hoặc **tên biến môi trường** ngoài repo, tuyệt đối không commit secret.
- Mọi quyết định sản phẩm đều phải có `review_date` trong `decision_audit_trail` để đối soát kết quả.

---

## Tài liệu tham khảo

- [ONBOARDING.md](ONBOARDING.md) - Checklist instantiate và thiết lập dự án mới
- [CODEBASE_MANIFEST.md](CODEBASE_MANIFEST.md) - Bản đồ cấu trúc toàn bộ repository
- [00_HARNESS_CORE/FAST_ROUTING_INDEX.md](00_HARNESS_CORE/FAST_ROUTING_INDEX.md) - Bảng định tuyến tra cứu nhanh tới các file SSOT
- [packs/web-analytics/README.md](packs/web-analytics/README.md) - Chi tiết stack GA4/GSC/GTM
- [packs/meta-ads/README.md](packs/meta-ads/README.md) - Chi tiết Meta Ads Insights & nguyên tắc an toàn
- [packs/backend-mcp/README.md](packs/backend-mcp/README.md) - Contract adapter backend qua MCP

---

## Yêu cầu

Python `>= 3.10`. Cài đặt toàn bộ dependencies tự động qua `product-os setup` (hoặc `./setup.sh`).

---

*Built for teams who want an embedded AI setup & execution operator, not another static dashboard.*
