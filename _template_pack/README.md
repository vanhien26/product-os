# DOMAIN PACK - MẪU THAM CHIẾU

Domain pack là lớp tùy biến của Product OS cho một dự án/danh mục cụ thể.
Kernel (00_HARNESS_CORE, 02_FRAMEWORKS, scripts lõi) giữ nguyên; mọi khác biệt
domain (thuật ngữ, funnel, nguồn data, báo cáo) nằm trong pack.

## Khi nào tạo domain pack?

- Dự án có thuật ngữ/chỉ số riêng không khớp kernel chung (ví dụ: W2A funnel, SoV SEO, GMV).
- Cần data adapter riêng ingest từ nguồn riêng (GA4 CSV, Stripe, PostHog, internal DB...).
- Cần glossary riêng (từ cấm, từ chuẩn của ngành).

## Cấu trúc pack

```text
packs/<ten-pack>/
├── README.md             # Mô tả pack: dùng cho dự án nào, phạm vi
├── config.patch.md       # (tùy chọn) ghi chú phần config.yaml cần điền cho pack này
├── glossary.md           # Từ điển thuật ngữ riêng: chuẩn/cấm, định nghĩa chỉ số
├── funnel.md             # Định nghĩa funnel riêng nếu khác funnel 4 bước chuẩn
├── ingest_<source>.py    # Data adapter: nguồn ngoài -> analytics.sqlite
└── reports/              # (tùy chọn) template báo cáo riêng của domain
```

## Quy tắc

1. Pack KHÔNG sửa file kernel. Nếu cần hành vi khác, override bằng config.yaml hoặc adapter.
2. Mọi adapter phải ghi vào đúng schema `07_ANALYTICS/schema.sql` và set
   `meta.dataset_mode = 'real'` khi nạp dữ liệu thật.
3. Glossary pack được guard bởi scripts/guard_vocabulary.py (packs/ nằm trong IGNORE_DIRS
   của kernel guard - pack tự chịu trách nhiệm quét glossary của mình nếu cần).
4. Ghi nhận pack mới vào `00_HARNESS_CORE/knowledge_registry.yaml` và `KNOWLEDGE_LOG.md`.
