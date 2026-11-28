# PACK: BACKEND-MCP (truy cập backend/CMS qua MCP)

Pack dành cho dự án có backend/CMS riêng (WordPress, WooCommerce, Strapi,
Haravan, Sapo, custom...) cần đưa dữ liệu vận hành vào data mart.

## Vai trò trong hệ thống

```
Backend/CMS <-> MCP server <-> agent/adapter -> fact_commerce_daily + dim_features
                (config.yaml > data_sources.mcp)
```

- MCP là **cầu nối truy cập**, không phải nguồn ingest trực tiếp.
- Adapter (script trong instance hoặc agent session) gọi MCP tools/resources
  để đọc orders/products/customers, chuẩn hóa rồi ghi SQLite.
- `fact_commerce_daily` là **nguồn doanh thu thật** - dùng đối soát với
  `fact_funnel_daily.revenue_vnd` (phía GA4) để phát hiện tracking leak
  (GA4 đo thiếu so với backend).

## Kích hoạt trong config.yaml

```yaml
data_sources:
  mcp:
    enabled: "true"
    backend_type: "haravan"        # wordpress | woocommerce | strapi | haravan | sapo | custom
    server: "npx @scope/mcp-server"  # command hoặc URL MCP server
    credentials_env: "HARAVAN_ACCESS_TOKEN"  # env var chứa token - KHÔNG commit
    target_table: "fact_commerce_daily"
```

## Contract cho adapter/agent

1. **Kết nối**: dùng `server` + credentials từ env `credentials_env`.
   Agent PHẢI hỏi user đường dẫn/config chi tiết - không tự đoán.
2. **Khám phá**: gọi `tools/list` + `resources/list` của MCP server để biết
   entity nào đọc được (orders, products, customers, posts...).
3. **Map entity -> dim_features**: mỗi product line/store/catalog quan trọng
   là 1 `feature_id` (category gợi ý: `commerce`, `catalog`, `store`).
   Upsert vào `dim_features`, không xóa feature cũ.
4. **Map entity -> fact_commerce_daily**:
   - `orders` = số đơn, `revenue` = tổng giá trị, `currency` = đơn vị gốc.
   - `source` = `backend_type` (hoặc `mcp:<server>` nếu custom).
   - `raw_count` = số bản ghi thô đọc được (audit truy vết).
5. **Idempotent**: ingest theo range ngày là replace đúng range đó,
   giống convention của `ingest_ga4_api.py` / `ingest_gsc_api.py`.
6. **dataset_mode**: chỉ set `meta.dataset_mode='real'` khi ghi được
   ít nhất 1 dòng; DB sample bị chặn.

## Ghi chú theo backend

| backend_type | Nguồn dữ liệu điển hình | Lưu ý |
|---|---|---|
| `wordpress` | Posts/pages qua WP REST API | Thường chỉ là content - cân nhắc có cần đưa vào data mart không |
| `woocommerce` | Orders, products, customers | `feature_id` map theo product category; revenue = order total |
| `strapi` | Content types tự định nghĩa | Cần user khai báo content type nào là "transactional" |
| `haravan` | Orders, products, customers qua Haravan API | Token per-shop; phân trang bắt buộc |
| `sapo` | Orders, products qua Sapo API | Token per-store; webhook có sẵn nếu cần near-realtime |
| `custom` | Tùy MCP server | User định nghĩa entity -> feature mapping trong domain pack |

## Khi nào KHÔNG cần pack này

- Dự án chỉ có website content (blog, landing) - GA4/GSC đủ.
- Backend không expose MCP/API - phải làm adapter riêng (REST/GraphQL)
  hoặc bỏ nguồn này, ghi nhận gap trong decision log.
