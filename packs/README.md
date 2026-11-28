# packs/ - DOMAIN PACKS

Mỗi thư mục con là một domain pack cho một dự án/danh mục cụ thể.

## Cách tạo pack mới

```bash
cp -r _template_pack packs/<ten-du-an>
# Sau đó điền:
#   packs/<ten-du-an>/README.md       - mô tả phạm vi
#   packs/<ten-du-an>/glossary.md     - thuật ngữ, chỉ số, từ cấm riêng
#   packs/<ten-du-an>/ingest_*.py     - data adapter từ nguồn thật
#   config.yaml                       - domain_pack: "packs/<ten-du-an>"
```

## Ví dụ pack

- `packs/<ten-du-an>/` - pack cho một web product bất kỳ (SEO/GEO, W2A funnel, GA4/GSC/GTM adapters)
- `packs/backend-mcp/` - pack truy cập backend/CMS qua MCP (WooCommerce, Haravan, Sapo, Strapi...)

## Lưu ý

- Kernel (00_HARNESS_CORE, 02_FRAMEWORKS, scripts/) KHÔNG chứa logic domain.
- Mọi khác biệt domain sống trong pack; kernel chỉ đọc qua config.yaml.
