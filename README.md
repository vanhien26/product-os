# Product OS Template

> Template "Knowledge as Code" cho bất kỳ dự án sản phẩm nào: kho tri thức
> Markdown có cấu trúc + Data Mart SQLite cục bộ + AI Product Manager (Klaus)
> phản biện độc lập kèm bộ ba Evidence.

Template này là kernel generic - không gắn domain cụ thể. Mọi khác biệt của dự án
(thuật ngữ, funnel, nguồn data, chiến lược) nằm trong `config.yaml` và `packs/`.

> **Lưu ý web:** với dự án web, data stack chuẩn là **GA4 + GSC + GTM** - đã có sẵn
> pack baseline tại `packs/web-analytics/` (glossary, funnel map, adapter ingest CSV).
> `config.yaml` mặc định trỏ `domain_pack: "packs/web-analytics"`.

## Instantiate cho dự án mới

> **Nhanh nhất:** `./.venv/bin/python scripts/init_project.py` - script hỏi đủ
> thông tin (project info, North Star, funnel, GA4/GSC/GTM, credentials path)
> rồi điền `config.yaml` tự động. Checklist đầy đủ: `ONBOARDING.md`.

1. Copy repo này về thư mục dự án (hoặc chạy intake ngay trong bản copy).
2. Điền `config.yaml` - thủ công hoặc qua `scripts/init_project.py`.
3. Chạy `./setup.sh` để tạo `.venv` và khởi tạo `07_ANALYTICS/data/analytics.sqlite`.
4. Với dự án web: `domain_pack` mặc định `packs/web-analytics`; điền
   `packs/web-analytics/ga4_event_map.yaml` (copy từ `.example`).
5. Chuẩn bị service account JSON ngoài repo + export env vars (xem ONBOARDING.md).
6. Copy `01_STRATEGIC_PLAN/STRATEGY_TEMPLATE.md` thành `STRATEGY_<NĂM>.md` và điền số liệu thật.
7. Nạp dữ liệu thật qua API adapter - tuyệt đối không dùng `--sample` cho phân tích kinh doanh.
8. Kiểm tra sức khỏe hệ thống bất cứ lúc nào: `./scripts/verify.sh` (11 smoke tests).

## Cấu trúc chính

- `00_HARNESS_CORE/` - hiến pháp tư duy, evidence contract, agent contracts, knowledge registry.
- `01_STRATEGIC_PLAN/STRATEGY_TEMPLATE.md` - template OKR/chiến lược (copy khi instantiate).
- `02_FRAMEWORKS/` - JTBD, First Principles, 4 Zones, Critical Thinking.
- `03_SKILLS/reporting-guidelines.md` - chuẩn trình bày báo cáo.
- `05_DOMAINS/` - slot tài liệu theo mảng sản phẩm.
- `06_PRD_SPECS/` - PRD master template 7 phần.
- `07_ANALYTICS/` - SQLite Data Mart (schema.sql, init_db.py, data_dictionary.md).
- `08_DECISION_LOG/` - decision log + incubator backlog.
- `scripts/` - CLI tools: query_analytics, prioritize_initiatives (RICE),
  track_decisions, validate_evidence, check_knowledge_freshness,
  check_knowledge_conflicts, guard_vocabulary, lib/ab_test_evaluator.
- `packs/` + `_template_pack/` - domain pack: glossary, funnel, data adapter riêng.
- `.agents/` - rules và skills của Klaus (AI PM).

## Quy tắc cứng

- Không En/Em Dash; không nhãn ưu tiên viết tắt; không số liệu không nguồn.
- Mọi phân tích theo format What -> So What -> Now What.
- Dữ liệu `dataset_mode=sample` cấm dùng kết luận kinh doanh.
- Python runtime: `./.venv/bin/python` (setup.sh tạo venv + cài pyyaml).
