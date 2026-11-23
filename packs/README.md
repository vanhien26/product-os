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

- `packs/momo-web/` - pack cho Web Platform MoMo (SEO/GEO, W2A funnel, GA4/GSC adapters)
- `packs/<side-project>/` - pack cho side project bất kỳ

## Lưu ý

- Kernel (00_HARNESS_CORE, 02_FRAMEWORKS, scripts/) KHÔNG chứa logic domain.
- Mọi khác biệt domain sống trong pack; kernel chỉ đọc qua config.yaml.
