# CODEBASE MANIFEST & PRODUCT OS OPERATING BLUEPRINT

> Template "Knowledge as Code" cho bất kỳ dự án sản phẩm nào.
> Điểm xuất phát bắt buộc cho mọi thành viên đội ngũ và AI Agent.

---

## 1. ĐỊNH DANH & BẢN CHẤT CỦA HỆ THỐNG

Đây là **Product OS Template** - kernel generic tái sử dụng cho nhiều dự án, kết hợp:

1. **Kho Tri thức có cấu trúc (Knowledge as Code):** Chiến lược, quy tắc tư duy, nghiên cứu sản phẩm và quyết định lưu dưới dạng Markdown sạch, version bằng Git.
2. **Trạm Dữ liệu phân tích cục bộ (Local Analytical Data Mart):** SQLite (`src/product_os/kernel/07_ANALYTICS/data/analytics.sqlite`) lưu số liệu phễu chuyển đổi. File DB là artifact - gitignored, regenerate bằng `setup.sh` + adapter.
3. **Bộ não Phản biện AI (Klaus - AI Product Manager):** Trợ lý phản biện độc lập bám số liệu, luôn kèm bộ ba Evidence (Product Benchmark, Research Paper, Incubator Idea).

## 2. RANH GIỚI KERNEL vs DOMAIN PACK (SSOT)

| Lớp | Phạm vi | Ai sửa |
|---|---|---|
| **Kernel** (bất biến giữa các dự án) | `src/product_os/kernel/00_HARNESS_CORE/`, `src/product_os/kernel/02_FRAMEWORKS/`, `src/product_os/kernel/03_SKILLS/`, `src/product_os/kernel/06_PRD_SPECS/`, `src/product_os/kernel/07_ANALYTICS/` (schema + scripts lõi), `src/product_os/kernel/08_DECISION_LOG/`, `src/product_os/kernel/scripts/` lõi, `src/product_os/`, `src/product_os/kernel/.agents/` | Template maintainer; thay đổi phải giữ generic, không hardcode domain |
| **Project Manifest** (per-instance) | `config.yaml` | Mỗi dự án tự điền khi instantiate |
| **Domain Pack** (per-domain) | `src/product_os/kernel/packs/<domain>/`, `src/product_os/kernel/05_DOMAINS/` | Tạo từ `src/product_os/kernel/_template_pack/` khi domain đủ lớn |

Nguyên tắc: kernel KHÔNG chứa tên dự án, thuật ngữ ngành, hay logic domain. Mọi khác biệt đi qua `config.yaml` (`project`, `data_sources`, `domain_pack`, `glossary_ref`) hoặc pack.

## 3. BẢN ĐỒ KIẾN TRÚC THƯ MỤC (TOPOLOGY)

```text
product_os/
├── CODEBASE_MANIFEST.md      # [SSOT] Bản đồ toàn cảnh + ranh giới Kernel/Domain
├── ONBOARDING.md             # Checklist instantiate dự án mới (intake 6 bước)
├── AGENTS.md                 # Quy chuẩn vận hành bắt buộc cho AI Agent
├── README.md                 # Hướng dẫn instantiate + khởi động nhanh
├── llms.txt                  # Manifest cho LLM đọc nhanh
├── config.yaml               # PROJECT MANIFEST - file duy nhất phải điền khi instantiate
├── setup.sh                  # Bootstrap: .venv + deps + init DB schema + guard từ vựng
│
├── src/product_os/kernel/00_HARNESS_CORE/          # KERNEL - hiến pháp tư duy & agent contracts
│   ├── THINKING_PROTOCOL.md  # What -> So What -> Now What
│   ├── EVIDENCE_CONTRACT.md  # Fact / Inference / Recommendation (+ evidence JSON schema)
│   ├── GROWTH_PRINCIPLES.md  # Funnel math, 4 Zones
│   ├── FAST_ROUTING_INDEX.md # Bảng định tuyến file SSOT
│   ├── AGENT_OPERATING_CONTRACT.md # Quy trình và giới hạn hành động của agent
│   ├── AGENT_CAPABILITIES.yaml    # Agent được phép làm gì
│   ├── AGENT_OUTPUT_CONTRACT.md   # Format output chuẩn
│   ├── AGENT_SAFETY_CONTRACT.yaml # Write/sync/secret boundaries
│   ├── model_routing.yaml         # Route activity -> provider/model + eval gate
│   ├── knowledge_registry.yaml    # Registry tri thức + độ mới
│   ├── KNOWLEDGE_LOG.md           # Nhật ký cập nhật tri thức
│
├── src/product_os/kernel/01_STRATEGIC_PLAN/
│   └── STRATEGY_TEMPLATE.md  # Template OKR - copy thành STRATEGY_<NĂM>.md
├── src/product_os/kernel/02_FRAMEWORKS/            # KERNEL - JTBD, First Principles, 4 Zones, Critical Thinking
├── src/product_os/kernel/03_SKILLS/                # KERNEL - reporting-guidelines.md (chuẩn trình bày)
├── src/product_os/kernel/05_DOMAINS/               # DOMAIN SLOT - tài liệu theo mảng sản phẩm (README hướng dẫn)
├── src/product_os/kernel/06_PRD_SPECS/             # KERNEL - PRD_MASTER_TEMPLATE.md + sample
├── src/product_os/kernel/07_ANALYTICS/             # KERNEL - Data Mart
│   ├── schema.sql            # Schema chuẩn: dim_*, fact_* (funnel/search/AI citation/
│   │                         #   commerce/index/ads) + meta + decision_audit_trail
│   ├── init_db.py            # Init schema; --sample để nạp dữ liệu demo (dataset_mode=sample)
│   ├── data_dictionary.md    # Từ điển dữ liệu
│   ├── eval/                 # Golden set, scorecard và contract eval tasks
│   └── data/analytics.sqlite # [GITIGNORED] artifact, không commit
├── src/product_os/kernel/08_DECISION_LOG/          # KERNEL - decision_log.md + incubator_backlog.md
│
├── src/product_os/kernel/scripts/                  # KERNEL - CLI tools
│   ├── init_project.py       # Intake dự án mới: hỏi thông tin, điền config.yaml
│   ├── check_project_state.py # Phân biệt template (còn token) và instance đã điền
│   ├── query_analytics.py    # Truy vấn funnel/summary/sql; --check-dataset
│   ├── prioritize_initiatives.py # RICE scoring, đọc initiatives.json hoặc CSV
│   ├── track_decisions.py    # Closed-loop: log quyết định -> đối soát sau 14-30 ngày
│   ├── validate_evidence.py  # Validate evidence JSON theo EVIDENCE_CONTRACT
│   ├── check_knowledge_freshness.py  # Phát hiện tri thức stale
│   ├── check_knowledge_conflicts.py  # Phát hiện link nội bộ gãy
│   ├── guard_vocabulary.py   # Quét từ cấm, En/Em Dash, nhãn ưu tiên viết tắt; --staged, --install-hook
│   ├── llm_client.py         # Gọi LLM theo model_routing.yaml + fallback + usage log
│   ├── test_data_pipeline.py # Regression test adapter/CTR/direction, không gọi API
│   ├── agent_check.py        # Preflight 11 cổng trước khi phân tích hoặc gọi LLM
│   ├── eval_routes.py        # Kiểm tra golden set + scorecard trước khi promote route LLM
│   ├── check_contracts.py    # Kiểm tra capability, approval, eval set, routing index
│   ├── verify.sh             # Smoke test toàn bộ kernel (22 checks, non-destructive)
│   └── lib/ab_test_evaluator.py     # Z-test 2 tỷ lệ, zero-dependency
│
├── src/product_os/           # KERNEL - Python package (CLI + MCP + preflight)
│   ├── cli.py                # 31 CLI command, dispatch + workspace resolve
│   ├── mcp_server.py         # 44 MCP tool (stdio), write tool qua approval gate
│   ├── preflight.py          # 11 cổng quyết định analysis_allowed / llm_allowed
│   ├── eval_gate.py          # Golden set + scorecard validation dùng chung
│   └── workspace.py          # Workspace discovery + session context
│
├── src/product_os/kernel/_template_pack/           # DOMAIN PACK MẪU - copy thành src/product_os/kernel/packs/<domain>/
│   ├── README.md             # Cấu trúc & quy tắc pack
│   ├── glossary.md           # Từ điển thuật ngữ mẫu
│   └── data_adapter_example.py # Ví dụ ingest CSV -> fact_funnel_daily
├── src/product_os/kernel/packs/                    # DOMAIN PACKS - mỗi thư mục = 1 dự án/danh mục
│   ├── web-analytics/        # PACK BASELINE cho web: GA4 + GSC + GTM
│   │   ├── README.md         #   Data stack chuẩn, nguyên tắc SSOT, credentials policy
│   │   ├── glossary.md       #   Thuật ngữ web analytics + chỉ số + từ cấm
│   │   ├── funnel.md         #   Map funnel web -> 4 bước fact_funnel_daily
│   │   ├── ga4_event_map.example.yaml # Mẫu map feature -> event/metric GA4 (có filter scope)
│   │   ├── _ingest_common.py #   Helper chặn ingest vào DB sample
│   │   ├── ingest_ga4_api.py #   GA4 Data API -> fact_funnel_daily (scope + range replace)
│   │   ├── ingest_gsc_api.py #   GSC API -> fact_search_daily (chunk tháng, range replace)
│   │   ├── ingest_ga4_csv.py #   GA4 CSV fallback -> fact_funnel_daily (upsert)
│   │   └── ingest_gsc_csv.py #   GSC CSV fallback -> fact_search_daily (upsert, CTR percent)
│   └── <domain-khac>/        # Pack riêng cho dự án/danh mục cụ thể
│
└── src/product_os/kernel/.agents/                  # KERNEL - Klaus AI PM
    ├── rules/klaus_pm.md     # SSOT định nghĩa Klaus + Evidence triad
    ├── rules/writing_style.md
    └── skills/               # business-growth, klaus-pm
```

## 4. CƠ CHẾ VẬN HÀNH 3 NẤC CỐT LÕI

1. **Tư duy Không số liệu trần trụi (No Naked Numbers):**
   Mọi con số phải có điểm so sánh (target, benchmark, baseline, kỳ trước).
2. **Cấu trúc tư duy 3 tầng bắt buộc:**
   * **What:** Hiện tượng thực tế, số liệu sạch là gì?
   * **So What:** Tác động kinh doanh, điểm gãy, rủi ro?
   * **Now What:** Hành động cụ thể kèm owner và thời hạn?
3. **Klaus phản biện:** cuối mọi phân tích chiến lược/sản phẩm, kích hoạt góc nhìn Klaus + bộ ba Evidence.

## 5. ENFORCEMENT BẰNG CODE (khác biệt cốt lõi vs "tài liệu quy định")

| Quy tắc | Cơ chế enforce |
|---|---|
| Không số liệu không nguồn | `src/product_os/kernel/scripts/validate_evidence.py` + `AGENT_OUTPUT_CONTRACT.md` |
| Không dữ liệu sample làm kết luận | `meta.dataset_mode` + `query_analytics.py --check-dataset` |
| Quyết định phải có outcome | `src/product_os/kernel/scripts/track_decisions.py` (closed-loop audit) |
| Tri thức không stale/mâu thuẫn | `check_knowledge_freshness.py` + `check_knowledge_conflicts.py` |
| Từ vựng & dấu gạch chuẩn | `src/product_os/kernel/scripts/guard_vocabulary.py --staged` |
| Agent không vượt quyền | `AGENT_SAFETY_CONTRACT.yaml` + `AGENT_CAPABILITIES.yaml` + `AGENT_MCP_TOOLS.yaml` (approval gate cho write tool) |
| Kernel không regression | `./src/product_os/kernel/scripts/verify.sh` - smoke test 22 checks sau mỗi thay đổi |
| Agent không phân tích khi cổng đỏ | `product-os agent-check` + `agent_preflight` qua MCP |
