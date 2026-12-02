# 05_DOMAINS - DOMAIN SLOTS

Thư mục này chứa tài liệu bóc tách theo từng mảng sản phẩm / danh mục nghiệp vụ của dự án.

## Cấu trúc khuyến nghị

```text
05_DOMAINS/
├── README.md              # file này
├── <domain-1>/            # ví dụ: onboarding, checkout, growth...
│   ├── strategy.md        # chiến lược riêng của mảng
│   ├── metrics.md         # chỉ số riêng, map vào funnel_stages của config.yaml
│   └── decisions.md       # quyết định riêng (hoặc ghi chung vào 08_DECISION_LOG)
└── <domain-2>/
```

## Nguyên tắc

- Mỗi domain con phải map được về `dim_features.category` hoặc `zone` trong Data Mart.
- Số liệu domain phải truy về `07_ANALYTICS/data/analytics.sqlite` - không để số liệu nằm rời rạc trong doc.
- Quyết định chiến lược quan trọng vẫn ghi tập trung vào `08_DECISION_LOG/decision_log.md`.
- Nếu domain đủ lớn và có glossary/funnel/data adapter riêng, cân nhắc tách thành `packs/<domain>/` thay vì để ở đây.
