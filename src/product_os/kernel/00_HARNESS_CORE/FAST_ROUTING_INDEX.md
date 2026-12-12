# FAST ROUTING INDEX (BẢNG ĐỊNH TUYẾN TRA CỨU NHANH)

Khi cần tìm thông tin hoặc giải quyết một bài toán cụ thể, tra cứu theo bảng chỉ mục này để nạp đúng file đích duy nhất.

## Định tuyến tri thức (Knowledge Routing)

| Chủ đề / Ý định tra cứu | File SSOT đích | Mục đích & Cách xử lý |
|---|---|---|
| **Instantiate dự án mới (intake)** | `scripts/init_project.py` + `00_HARNESS_CORE/API_SETUP_GUIDE.md` | `product-os init` tạo `.product-os/`; script hỏi đủ thông tin project + credentials. |
| **Yêu cầu tích hợp nguồn/MCP mới** | `packs/README.md` | Flow tích hợp pack: loại tích hợp -> credentials -> wire checklist -> verify -> guardrails. |
| **Tổng quan toàn bộ hệ thống** | `00_HARNESS_CORE/AGENT_OPERATING_CONTRACT.md` + `00_HARNESS_CORE/AGENT_CAPABILITIES.yaml` | Contracts vận hành và capability registry của agent. |
| **Cấu hình dự án, nguồn data, domain pack** | `config.yaml` | Project Manifest - file duy nhất cần điền khi instantiate. |
| **Quy tắc tư duy, Viết tài liệu** | `00_HARNESS_CORE/THINKING_PROTOCOL.md` | Cấu trúc What -> So What -> Now What. |
| **Hợp đồng bằng chứng, Kiểm tra số** | `00_HARNESS_CORE/EVIDENCE_CONTRACT.md` | Phân tầng Fact, Inference, Recommendation. |
| **Quyền hạn & giới hạn agent** | `00_HARNESS_CORE/AGENT_OPERATING_CONTRACT.md` | Agent được làm gì, không được làm gì. |
| **Định dạng output chuẩn của agent** | `00_HARNESS_CORE/AGENT_OUTPUT_CONTRACT.md` | Format báo cáo, evidence JSON, deliverable. |
| **Ranh giới an toàn của agent** | `00_HARNESS_CORE/AGENT_SAFETY_CONTRACT.yaml` | Write boundary, secret policy, sync boundary. |
| **Registry tri thức & độ mới** | `00_HARNESS_CORE/knowledge_registry.yaml` | Danh mục nguồn tri thức, last_reviewed, owner. |
| **Nhật ký cập nhật tri thức** | `00_HARNESS_CORE/KNOWLEDGE_LOG.md` | Lịch sử thay đổi knowledge base. |
| **Mục tiêu, OKRs, Chiến lược** | `01_STRATEGIC_PLAN/STRATEGY_TEMPLATE.md` | Template - copy thành STRATEGY_<NĂM>.md khi instantiate. |
| **Khung tư duy sản phẩm** | `02_FRAMEWORKS/` | JTBD, First Principles, 4 Zones, Critical Thinking. |
| **Chuẩn trình bày báo cáo** | `03_SKILLS/reporting-guidelines.md` | Format 3 tầng, cấm từ, tag [D][R][F]. |
| **Tài liệu theo mảng sản phẩm** | `05_DOMAINS/` | Slot domain con; hoặc tách thành packs/. |
| **Soạn thảo hoặc Review PRD** | `06_PRD_SPECS/PRD_MASTER_TEMPLATE.md` | Mẫu đặc tả tính năng 7 phần chuẩn. |
| **Sổ cái quyết định** | `08_DECISION_LOG/decision_log.md` | Tra cứu lịch sử rẽ nhánh chiến lược. |
| **Sổ cái ươm mầm sáng kiến** | `08_DECISION_LOG/incubator_backlog.md` | Danh mục ý tưởng thử nghiệm. |
| **Phản biện AI Product Manager (Klaus)** | `.agents/rules/klaus_pm.md` | Kích hoạt bộ ba Evidence kiểm chứng. |
| **Domain pack mẫu (glossary, adapter)** | `_template_pack/` | Copy thành packs/<domain>/ cho dự án mới. |
| **Web analytics stack (GA4/GSC/GTM)** | `packs/web-analytics/README.md` | Pack baseline cho dự án web: glossary, funnel map, ingest CSV. |
| **Backend/CMS qua MCP** | `packs/backend-mcp/README.md` | Contract adapter MCP -> `fact_commerce_daily` + `dim_features` (WooCommerce, Haravan, Sapo, Strapi...). |
| **Nạp dữ liệu GA4 vào funnel (API)** | `packs/web-analytics/ingest_ga4_api.py` | GA4 Data API + event map -> `fact_funnel_daily`. Env: GA4_PROPERTY_ID, GA4_CREDENTIALS_PATH. |
| **Nạp dữ liệu GA4 vào funnel (CSV)** | `packs/web-analytics/ingest_ga4_csv.py` | CSV chuẩn hóa -> `fact_funnel_daily`, set dataset_mode='real'. |
| **Nạp dữ liệu GSC vào search demand (API)** | `packs/web-analytics/ingest_gsc_api.py` | GSC API -> `fact_search_daily`, chunk tháng + phân trang. Env: GSC_SITE_URL, GSC_CREDENTIALS_PATH. |
| **Nạp dữ liệu GSC vào search demand (CSV)** | `packs/web-analytics/ingest_gsc_csv.py` | CSV export GSC -> `fact_search_daily`. |
| **Map event GA4 -> funnel** | `packs/web-analytics/ga4_event_map.example.yaml` | Copy thành ga4_event_map.yaml (gitignored) rồi điền. |
| **Khám phá event từ GTM export** | `packs/web-analytics/ingest_gtm_export.py` | Đọc container export JSON -> ga4_event_map.draft.yaml gợi ý event/measurement ID. Không động DB. |
| **Thuật ngữ web analytics chuẩn** | `packs/web-analytics/glossary.md` | Sessions, key events, organic vs paid, event naming. |
| **Review SEO/GEO sau scan** | `packs/web-analytics/seo_geo_review.md` | Đối chiếu lỗi kỹ thuật, intent, schema và GSC/GA4 trước khi đề xuất sửa. |
| **AI citation từ Bing và Clarity** | `packs/web-analytics/ai_citations.md` | Điều kiện kết nối, ý nghĩa từng nguồn và CSV contract. |
| **Meta Ads (Insights & Guardrails)** | `packs/meta-ads/README.md` | Nạp Meta Marketing API / CSV -> `fact_ads_daily` + đối soát `v_ads_blended_roas`. |
| **Audit Meta Ads & Blended ROAS** | `.agents/skills/meta-ads-audit/SKILL.md` | Quy trình 4 bước audit ROAS thật, Learning Phase, Creative Fatigue + `packs/meta-ads/benchmarks.yaml`. |
| **Google Ads (MCP + Ingest + Guardrails)** | `packs/google-ads/README.md` | google-ads-mcp (GAQL query, propose-and-confirm) + ingest API/CSV -> `fact_ads_daily` source=`google_ads`, đối soát Blended ROAS. |
| **Nạp Google Ads (API)** | `packs/google-ads/ingest_google_ads_api.py` | GAQL `FROM ad_group` qua REST searchStream + ADC -> `fact_ads_daily`. Env: GOOGLE_ADS_CUSTOMER_ID, GOOGLE_ADS_LOGIN_CUSTOMER_ID. CLI: `product-os ingest google-ads --days 30`. |
| **Nạp Google Ads (CSV)** | `packs/google-ads/ingest_google_ads_csv.py` | CSV export Google Ads UI -> `fact_ads_daily`. CLI: `product-os ingest google-ads-csv <file.csv>`. |
| **Nạp doanh thu Backend (CSV)** | `packs/backend-mcp/ingest_commerce_csv.py` | CSV đơn hàng -> `fact_commerce_daily` để đối soát GA4 và Meta Ads. |
| **SEO bên ngoài (backlink/keyword/SERP)** | `packs/seo-intelligence/README.md` | Pack CSV adapters -> `fact_backlink_snapshot`, `fact_keyword_snapshot`, `fact_serp_snapshot` + views `v_backlink_profile`, `v_keyword_business_impact`. |
| **Nạp backlink CSV** | `packs/seo-intelligence/ingest_backlinks_csv.py` | Export Ahrefs/Semrush -> snapshot theo ngày, so sánh new/lost links. CLI: `product-os ingest backlinks-csv <file.csv>`. |
| **Nạp keyword demand CSV** | `packs/seo-intelligence/ingest_keywords_csv.py` | Volume/difficulty/CPC từ nguồn ngoài -> `fact_keyword_snapshot`. |
| **Nạp SERP competitor CSV** | `packs/seo-intelligence/ingest_serp_csv.py` | Top N kết quả theo keyword -> `fact_serp_snapshot`, phát hiện content gap. |
| **Dịch metric SEO -> business impact** | `.agents/skills/seo-impact-review/SKILL.md` | Quy trình review keyword/backlink gắn revenue ước lượng + glossary bắt buộc. |

## Định tuyến dữ liệu & công cụ (Data & Tool Routing)

| Ý định | Lệnh / File đích | Ghi chú |
|---|---|---|
| **Truy vấn số liệu phễu** | `scripts/query_analytics.py` | `--summary`, `--funnel <feature_id>`, `--sql "..."` |
| **Kiểm tra chất lượng dataset** | `scripts/query_analytics.py --check-dataset` | Báo sample/real/stale theo meta table. |
| **Xếp hạng ưu tiên sáng kiến (RICE)** | `scripts/prioritize_initiatives.py` | Đọc initiatives.json trong 08_DECISION_LOG hoặc CSV; fallback demo có cảnh báo SAMPLE. |
| **Đánh giá ý nghĩa thống kê A/B Test** | `scripts/lib/ab_test_evaluator.py` | Tính cỡ mẫu, p-value, tỷ lệ thắng. |
| **Đối soát kết quả quyết định** | `scripts/track_decisions.py` | `--list`, `--check-due`, `--close <id>`. |
| **Kiểm chứng evidence deliverable** | `scripts/validate_evidence.py` | Validate evidence JSON trước khi trình bày. |
| **Phát hiện tri thức stale** | `scripts/check_knowledge_freshness.py` | Quét knowledge_registry.yaml. |
| **Phát hiện mâu thuẫn tri thức** | `scripts/check_knowledge_conflicts.py` | Quét số liệu/định nghĩa xung đột. |
| **Kiểm soát từ vựng & dấu gạch** | `scripts/guard_vocabulary.py` | `--staged` trước commit, `--install-hook`. |
| **Khởi tạo môi trường** | `product-os setup` | Init data mart schema trong `.product-os/07_ANALYTICS/data/`. |
| **Kiểm tra trạng thái template/instance** | `scripts/check_project_state.py` | Exit 2 = `config.yaml` còn token `{{...}}`, chưa instantiate. `--json` trả lifecycle state: TEMPLATE/CONFIGURED/SAMPLE/ACTIVE/STALE. |
| **Validate data mart theo contract** | `scripts/check_data_contract.py` | Đối chiếu analytics.sqlite với `07_ANALYTICS/data_contract.yaml`: bảng/cột/kiểu cột, meta.dataset_mode, format date, freshness (WARN stale, `--strict` = FAIL). Exit 2 = chưa có DB. |
| **Scan website sau onboarding** | `scripts/scan_web.py` | Technical audit HTML/HTTP công khai: on-page, render-blocking, redirects, security headers, internal link graph, GEO signals. Xuất web_scan.md và JSON trong reports/. |
| **Tạo review web từ scan và GSC** | `scripts/build_web_review.py` | Nhóm lỗi, nêu độ phủ và nguồn dữ liệu, định hướng technical, content, topic, E-E-A-T, CRO. |
| **Operating loop 3 pha** | `00_HARNESS_CORE/OPERATING_LOOP.md` | SSOT khung vận hành: Establishment -> Scan & Action -> Loop. Mọi tính năng phải thuộc 1 pha; exit criteria từng pha; gaps cần bịt. |
| **SEO/GEO/AEO research SSOT** | `00_HARNESS_CORE/SEO_GEO_RESEARCH_SSOT.md` | Timeline Google updates 2025, số liệu AI Overviews/AIO CTR, GEO papers, AI crawler taxonomy, llms.txt evidence, ánh xạ vào scan checks. Review hàng quý. |
| **Hướng dẫn cài API/credentials** | `00_HARNESS_CORE/API_SETUP_GUIDE.md` | Setup Service Account GA4/GSC, scope, quota, env vars, lỗi thường gặp, PSI API, backend MCP tokens, checklist thêm API mới. |
| **Core Web Vitals audit** | `scripts/check_cwv.py` | PSI API: LCP/INP/CLS lab + field data, verdict theo ngưỡng Search Essentials. Input từ --url/--from-scan/--from-gsc. Cần `PSI_API_KEY`. Output cwv.md trong reports/. |
| **Chạy Operating Loop** | `scripts/loop.py` | 1 chu kỳ Loop: ingest/inspect/audit/knowledge/dashboard + evaluate_signals in tín hiệu quay lại Scan. CLI: `product-os loop`. Cron: docstring có ví dụ. |
| **Index coverage per URL** | `packs/web-analytics/ingest_gsc_inspect.py` | GSC URL Inspection API -> `fact_index_daily` (verdict, coverage_state, google_canonical). Quota ~2000/ngày - chỉ top pages. CLI: `product-os ingest gsc-inspect`. |
| **Audit kỹ thuật URL/HTML/CSS/JS** | `.agents/skills/seo-technical-audit/` | Quy trình scan -> đọc findings -> check sâu CSS/JS thủ công -> đối chiếu GSC/GA4. |
| **Review content/E-E-A-T/topical** | `.agents/skills/seo-content-review/` | Map query->intent->trang, chấm E-E-A-T, topical map, brief sửa từng trang. |
| **Keyword Clustering & Content Plan** | `.agents/skills/keyword-clustering-strategy/` | Gom nhóm từ khóa theo intent, thiết kế Topic Cluster, chấm Opportunity Score và lập Content Plan. |
| **Content Lifecycle Refresh** | `.agents/skills/content-lifecycle-refresh/` | Rà soát bài cũ theo dữ liệu GSC và phân loại hành động Scale - Refresh - Merge - Prune. |
| **Review CRO/web tactics** | `.agents/skills/seo-cro-review/` | Funnel CVR, tracking audit, thử nghiệm chuyển đổi có guardrail + decision log. |
| **Nạp AI citation CSV** | `packs/web-analytics/ingest_ai_citations_csv.py` | CSV chuẩn hóa Bing/Clarity -> fact_ai_citations, giữ riêng source và report view. |
| **Kiểm tra eval route LLM** | `scripts/eval_routes.py` | Đối chiếu golden set 14 task và scorecard; chặn `eval_status=passed` khi chưa có điểm thực tế. |
| **Kiểm tra agent contracts** | `scripts/check_contracts.py` | 5 nhóm: pending routes, capability coverage, approval rights, contract eval set (16 task), routing index paths. |
| **Verify toàn bộ kernel (smoke test)** | `./scripts/verify.sh` | 22 checks non-destructive; chạy sau mọi thay đổi scripts/schema. |
| **CI gate trên push/PR** | `scripts/verify.sh` | Bootstrap, verify, preflight report và test contract trước khi merge. |
| **Dashboard trực quan (static HTML)** | `scripts/build_dashboard.py` | Sinh `dashboard.html` self-contained: funnel, search, commerce, knowledge, decisions, RICE, event map, pipeline. Chạy lại sau mỗi ingest. |
| **Preflight trước khi phân tích** | `product-os agent-check` / `scripts/agent_check.py` | Chạy 11 cổng: context, dataset, MCP, CLI, eval routing, freshness, capability, safety, evidence, docs, skills. `analysis_allowed=false` thì dừng, không kết luận số liệu. |
| **MCP server (agent "Product OS")** | `product-os mcp` | Stdio MCP server expose tools query + command (audit_seo, check_funnel, draft_prd), xem bảng MCP bên dưới. |

## MCP tools (44)

| Tool | Mục đích |
|---|---|
| `agent_preflight` | Chạy toàn bộ cổng chặn và trả `ready`, `analysis_allowed`, `llm_allowed`, `gates`. Gọi trước mọi phân tích. |
| `daily_ops_check` | Vận hành đầu ngày xuyên kênh (read-only): ads spend/CPA kỳ này so kỳ trước, search clicks, quyết định quá hạn, approval chờ duyệt. |
| `list_projects` | Portfolio nhiều dự án: workspace con kèm dataset, quyết định mở/quá hạn và sức khỏe Knowledge Base từng dự án. |
| `propose_change_set` | Tạo đề xuất thay đổi ads (chưa áp dụng), chặn ngân sách lệch quá 20%. |
| `preview_change_set` | Xem trước thay đổi before/after của một đề xuất. |
| `apply_change_set` | Áp dụng change set sau phê duyệt của người thật, mặc định dry-run, live fail-closed. |
| `rollback_change_set` | Tạo bản đảo ngược cho change set đã áp dụng, vẫn cần duyệt riêng. |
| `get_session_context` | Gói ngữ cảnh khởi động 1 lần gọi: template/instance, dataset, decisions, web health, preflight. |
| `audit_seo` | Audit brief tổng hợp từ dữ liệu hiện có: technical, index coverage, CWV. |
| `check_funnel` | Funnel health per feature: visits -> conversions, điểm rớt CVR. |
| `draft_prd` | Trả PRD master template + hướng dẫn điền. |
| `product_os_status` | Tổng quan nhanh: project, dataset mode, số dòng các bảng, ingest gần nhất. |
| `check_dataset` | Sức khỏe dataset: mode (empty/sample/real), độ mới ingest, cảnh báo. |
| `query_funnel` | Số liệu funnel theo ngày. `feature_id` để trống = tất cả features. |
| `query_funnel_summary` | Tổng hợp funnel per feature: visits -> engagements -> conversions -> value + CVR. |
| `query_search` | Top keywords GSC theo impressions: clicks, impressions, ctr, position trung bình. |
| `query_commerce` | Doanh thu backend theo source (woocommerce/haravan/sapo...) để đối soát GA4. |
| `query_ads` | Chi tiêu Meta Ads theo campaign và đối soát Blended ROAS với backend. |
| `check_ads_action_guard` | Chốt chặn bắt buộc trước khi thực thi hành động Ads (Meta/Google) qua MCP; tham số `platform` chọn nguồn guardrails, `landing_url` kiểm tra sức khỏe trang đích. |
| `analyze_paid_organic_overlap` | Đối chiếu từ khóa Top Organic (GSC) với chiến dịch Ads đang chi tiền để phát hiện nguy cơ ăn mòn traffic. |
| `check_search_updates` | Lấy danh sách Google Core/Spam/Ranking updates gần đây từ Google Search Status Dashboard. |
| `find_seo_cannibalization` | Keyword có >=2 URL cùng nhận traffic (GSC) -> gộp intent/canonical/301. Module `product_os.gsc_growth`. |
| `find_striking_distance` | Keyword hạng 4-20, impressions cao, CTR thấp hơn benchmark vị trí -> quick win title/meta/internal link. |
| `find_content_decay` | URL tụt clicks/position giữa 2 kỳ 28 ngày -> Content Refresh; `demand_collapse_suspected` cảnh báo check algorithm update trước. |
| `generate_content_brief` | Dàn ý bài viết từ GSC keywords thật + `recall_memory` insights theo topic/feature_key; output outline sections + internal links + cannibalization warnings. |
| `list_decisions` | Decision audit trail. Lọc theo `IN_PROGRESS`, `ACHIEVED`, `MISSED` hoặc tất cả. |
| `log_decision` | Ghi quyết định mới vào decision audit trail (closed-loop) và đồng bộ Hybrid Memory. |
| `log_insight` | Ghi nhận customer insight mới và gắn liên kết feature vào Hybrid Memory. |
| `recall_memory` | Truy xuất lịch sử quyết định và insight khách hàng qua FTS5 + Graph 1-hop. `as_of=YYYY-MM-DD` truy vấn trạng thái tại thời điểm đó. |
| `log_jtbd` | Ghi Job-To-Be-Done có cấu trúc (situation/motivation/outcome/workaround) vào Memory Graph, edge SERVES tới feature. |
| `feature_intelligence` | Sức khỏe funnel theo feature: CVR từng bước, trend vs kỳ trước, số insight/decision gắn qua graph. Module `product_os.product_intel`. |
| `generate_prd_brief` | Dàn ý PRD deterministic từ evidence: insights + JTBD + decisions + search demand + striking distance + funnel baseline. |
| `recommend_initiatives` | Decision engine nhẹ: signals -> initiative ứng viên có RICE score heuristic (striking distance, decay, cannibalization, CVR gap, insight severity). |
| `evaluate_ab_test` | Đánh giá ý nghĩa thống kê A/B test (two-proportion z-test), wrapper `scripts/lib/ab_test_evaluator.py`. |
| `agent_run_start` | Mở agent run (goal + plan). Mọi MCP tool call sau đó tự trace vào `agent_steps` - nền tảng resume sau interruption. Module `product_os.agent_runtime`. |
| `agent_run_finish` | Đóng run hiện tại (DONE/FAILED/PAUSED + summary). |
| `agent_run_status` | Trạng thái run + toàn bộ steps (tool, tier, duration, error). |
| `agent_run_resume` | Resume: steps đã xong, steps lỗi, plan còn lại, gợi ý bước kế. |
| `agent_request_approval` / `agent_resolve_approval` | Hàng đợi phê duyệt human cho action rủi ro trước khi execute. |
| `get_project_profile` | Project profile non-secret: tên, domain, owner, North Star, funnel stages. |
| `search_knowledge` | Tìm keyword trong các file knowledge đã đăng ký (registry paths). |
| `query_index_coverage` | Tổng quan Index Coverage mới nhất từ `fact_index_daily`. |
| `get_web_health_summary` | Tóm tắt web_scan.json và cwv.json trong reports/. |

## CLI commands (31)

| Lệnh | Mục đích |
|---|---|
| `product-os init` | Clone template thành workspace mới. |
| `product-os setup` | Tạo `.venv`, cài package, init Data Mart. |
| `product-os probe` | Đọc codebase đích, gợi ý domain pack. |
| `product-os intake` | Intake tương tác, điền Project Manifest. |
| `product-os scan` | Technical audit website công khai. |
| `product-os cwv` | Audit Core Web Vitals qua PSI API. |
| `product-os loop` | Chạy một chu kỳ Operating Loop. |
| `product-os review-web` | Tổng hợp scan và GSC thành review. |
| `product-os ingest` | Nạp GA4/GSC/GTM/Meta Ads/Google Ads/commerce vào Data Mart. |
| `product-os notify-indexnow` | Ping IndexNow (api.indexnow.org) URL mới/sửa -> nhanh vào chỉ mục Bing + AI Search dùng Bing. Cần `--host --key` + `--urls/--url-file/--from-scan`; `--dry-run` để xem payload. |
| `product-os dashboard` | Sinh dashboard HTML self-contained. |
| `product-os query` | Truy vấn funnel, search, commerce, ads. |
| `product-os decide` | Ghi và đối soát quyết định. |
| `product-os prioritize` | Chấm điểm RICE cho sáng kiến. |
| `product-os verify` | Chạy smoke test toàn kernel. |
| `product-os doctor` | Chẩn đoán workspace và nguồn dữ liệu. |
| `product-os first-report` | Sinh hướng dẫn báo cáo đầu tiên và action queue. |
| `product-os health` | Kiểm tra sức khỏe nguồn dữ liệu. |
| `product-os actions` | Xem scan action queue. |
| `product-os knowledge-check` | Kiểm tra freshness và conflict của kho tri thức. |
| `product-os secrets` | Quản lý secret vault cục bộ. |
| `product-os context` | In JSON ngữ cảnh khởi động gọn, gồm preflight. |
| `product-os agent-check` | Preflight các cổng trước khi phân tích hoặc gọi LLM. |
| `product-os daily-check` | Vận hành đầu ngày: Web/Search + Ads + quyết định quá hạn + approval chờ duyệt (read-only). |
| `product-os approvals` | Hàng đợi phê duyệt của người thật ngoài MCP: list / approve / reject với --by. |
| `product-os projects` | Portfolio nhiều dự án dưới thư mục gốc: dataset, quyết định, Knowledge Base từng dự án. |
| `product-os changes` | Mặt phẳng thực thi thay đổi ads: propose, list, preview, apply sau phê duyệt, rollback. |
| `product-os eval-routes` | Kiểm tra golden set và scorecard route LLM. |
| `product-os seo-impact` | Báo cáo SEO gắn business impact: keyword->revenue, backlink new/lost, SERP gap, glossary metric. |
| `product-os ui` | Chạy dashboard web local (UI app) để khám phá dữ liệu và tính năng. |
| `product-os mcp` | Chạy MCP server stdio. |
