# OPERATING LOOP - ESTABLISHMENT -> SCAN & ACTION -> LOOP

> Version: 1.0 | Vai trò: SSOT khung vận hành product_os.
> Mọi tài sản trong repo (scripts, packs, skills, contracts) tồn tại để
> phục vụ một trong 3 pha dưới đây. Khi thêm tính năng mới, hỏi: nó thuộc
> pha nào? Nếu không thuộc pha nào -> không nên có.

```
ESTABLISHMENT          SCAN & ACTION              LOOP
(chạy 1 lần,          (định kỳ + on-demand)      (liên tục)
 lặp lại khi đổi lớn)        |                        |
setup/intake ──► scan ──► review ──► decide ──► ingest ──► audit ──► dashboard
credentials      cwv       skills     log      định kỳ    đối soát    refresh
features/map     gsc-      3 nhánh    RICE                freshness    │
event map        inspect   review     prioritize                       │
backfill ingest                                       └── tín hiệu xấu ──┘
                                                      quay lại Scan & Action
```

---

## PHA 1 - ESTABLISHMENT

**Mục tiêu:** workspace sẵn sàng đo và ra quyết định. Chạy một lần khi
onboard dự án mới; lặp lại từng phần khi có thay đổi lớn (đổi tracking,
thêm nguồn dữ liệu, đổi funnel).

| Việc | Công cụ | Output |
|---|---|---|
| Scaffold workspace | `product-os init` + `product-os setup` | `./product-os/` trong repo đích |
| Intake thông tin | `product-os intake` | `config.yaml` điền đủ token |
| Credentials | `API_SETUP_GUIDE.md` | SA JSON ngoài repo + env vars |
| Khai báo features | (TODO: loop trong init_project) | `dim_features` có rows |
| Event map | `ingest gtm` -> review draft -> `ga4_event_map.yaml` | Funnel events map đúng |
| Search demand | `search_demand_keywords` trong config | Seed cho `dim_search_demand` |
| Backfill lần đầu | `product-os ingest ga4 --days N`, `ingest gsc`, `ingest gsc-inspect` | `dataset_mode='real'` |

**Exit criteria (đủ điều kiện sang pha 2):**
- `product-os doctor` sạch, `check-dataset` báo `real` + có fact rows
- `ga4_event_map.yaml` đã review (không còn file `.draft`)
- `dim_features` có ít nhất 1 feature active
- Dashboard render không còn empty state

---

## PHA 2 - SCAN & ACTION

**Mục tiêu:** biến dữ liệu thành quyết định có đo lường. Chạy theo sự
kiện (sau release, sau core update, định kỳ tháng) và on-demand khi user
hỏi audit/review.

| Việc | Công cụ | Output |
|---|---|---|
| Technical audit URL | `product-os scan --url ...` | `reports/web_scan.{json,md}` |
| CWV | `product-os cwv --from-scan/--from-gsc` (cần `PSI_API_KEY`) | `reports/cwv.{json,md}` |
| Index coverage | `product-os ingest gsc-inspect --from-gsc --top 50` | `fact_index_daily` |
| Web review tổng hợp | `product-os review-web` | `reports/web_review.md` |
| Deep review theo nhánh | skills `seo-technical-audit` / `seo-content-review` / `seo-cro-review` | Brief sửa từng trang |
| Query data mart | `product-os query` / MCP tools | Số liệu funnel/search/commerce/index |
| Ưu tiên sáng kiến | `product-os prioritize` | RICE ranking |
| Ghi quyết định | `product-os decide --add` hoặc MCP `log_decision` | `decision_audit_trail` row có baseline/target/review_date |

**Exit criteria:** mỗi phiên scan kết thúc bằng (a) danh sách tối đa 3
hành động có bằng chứng, (b) ít nhất 1 decision log nếu có thay đổi đo
được, (c) dashboard rebuild.

---

## PHA 3 - LOOP

**Mục tiêu:** hệ thống tự phát hiện khi nào cần quay lại pha 2.
Chạy liên tục theo lịch; phần lớn là thói quen vận hành, không phải code.

| Việc | Tần suất | Công cụ | Tín hiệu quay lại Pha 2 |
|---|---|---|---|
| Loop cycle tổng | daily: `--ingest --audit --dashboard`; weekly thêm `--inspect 50`; monthly thêm `--cwv` | `scripts/loop.py` (CLI: `product-os loop`) | Script tự in danh sách tín hiệu: dataset stale/sample, decision quá hạn/MISSED, index verdict != PASS, CWV poor, knowledge stale |
| Đối soát decisions | hàng tuần | `track_decisions.py --audit` | Decision `MISSED` -> review lại giả thuyết |
| Index re-inspect | hàng tuần/tháng, top pages | `ingest gsc-inspect` | `coverage_state` chuyển FAIL/PARTIAL mới |
| CWV re-check | hàng tháng hoặc sau release perf | `check_cwv.py` | Metric tụt khỏi ngưỡng good |
| Knowledge freshness | hàng tuần | `product-os knowledge-check` | File SSOT stale/conflict |
| Dashboard refresh | sau mỗi ingest/decision | `build_dashboard.py` | - |
| SSOT review | hàng quý | `SEO_GEO_RESEARCH_SSOT.md` mục 9 | Update Google algo/GEO landscape |

**Nguyên tắc loop:** không chạy ingest mà không ai đọc kết quả - ingest
là phương tiện, quyết định là sản phẩm. Nếu 2 chu kỳ liên tiếp không có
decision mới từ data, loop đang chạy không mục đích -> dừng bớt nguồn
ít giá trị nhất.

---

## GAPS ĐÃ BIẾT (cần bịt để loop khép kín)

1. ~~Scheduler~~ **ĐÃ CÓ**: `scripts/loop.py` / `product-os loop` chạy cả
   chu kỳ + in tín hiệu. Còn lại: user tự gắn cron/launchd (script in sẵn
   ví dụ trong docstring). Cân nhắc thêm `scripts/install_schedule.sh`
   generate cron entry khi cần.
2. **Features loop trong intake**: `dim_features` vẫn phải điền tay.
3. **Dashboard**: chưa có section Index coverage (`fact_index_daily`) và
   CWV (`reports/cwv.md`).
4. ~~Alerting~~ **ĐÃ CÓ (mức cơ bản)**: `loop.py` evaluate_signals in danh
   sách tín hiệu + `--strict` exit 1 cho cron alert. Chưa có push
   notification (email/Slack) - cần quyết định kênh alert riêng.
