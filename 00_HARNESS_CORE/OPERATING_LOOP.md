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
| Khai báo features | `init_project.py` (tự seed nếu bỏ trống) | `dim_features` có rows |
| Event map | `ingest gtm` -> review draft -> `ga4_event_map.yaml` | Funnel events map đúng |
| Search demand | `search_demand_keywords` trong config | Seed cho `dim_search_demand` |
| Backfill lần đầu | `product-os ingest ga4 --days N`, `ingest gsc`, `ingest gsc-inspect`, `ingest meta-ads --days 30` (hoặc `meta-ads-csv`, `commerce-csv`) | `dataset_mode='real'` |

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
| Deep review theo nhánh | skills `seo-technical-audit` / `seo-content-review` / `seo-cro-review` / `meta-ads-audit` | Brief sửa từng trang / Ad Set |
| Query data mart | `product-os query` / MCP tools (`query_ads`, `query_commerce`...) | Số liệu funnel/search/commerce/ads/index |
| Chốt chặn thao tác Ads | MCP `check_ads_action_guard` + `packs/meta-ads/benchmarks.yaml` | Chỉ cho phép tạo `PAUSED` khi đủ duyệt |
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
| Đối soát Meta Ads | hàng ngày / tuần | `ingest meta-ads` + `ingest commerce-csv` + `query_ads` | `platform_roas` lệch `true_blended_roas` hoặc Creative Fatigue |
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

---

## QUY TRÌNH SET META ADS TỰ ĐỘNG QUA AGENT (HUMAN-IN-THE-LOOP)

Mặc định hệ thống chạy ở `access_mode: read_only`. Chỉ khi khách hàng yêu cầu set ads qua agent (bật `access_mode: read_write_paused`), agent bắt buộc thu thập đủ **5 nhóm thông tin đầu vào** dưới đây trước khi chạy `check_ads_action_guard`:

### 1. Checklist thông tin bắt buộc yêu cầu khách hàng cung cấp
| Nhóm thông tin | Các trường bắt buộc phải hỏi | Mục đích kiểm soát |
|---|---|---|
| **Tài sản Meta & Quyền** | `META_AD_ACCOUNT_ID` (`act_...`), Fanpage ID, Instagram Account ID (nếu chạy IG), Pixel/Dataset ID, System User Token (`META_ACCESS_TOKEN` có scope `ads_management`) | Tránh tạo nhầm tài khoản/trang, không dùng token cá nhân |
| **Chốt chặn tài chính** | Ngân sách ngày tối đa (daily budget cap), tổng ngân sách chiến dịch, `target_blended_roas`, `max_cpa`, xác nhận đã đặt Account Spending Limit trong Meta Billing | Điền `packs/meta-ads/benchmarks.yaml`, khóa trần rủi ro chi tiêu |
| **Mục tiêu & Cấu trúc** | Mục tiêu chiến dịch (Sales, Leads, Traffic...), sự kiện tối ưu (Purchase, Lead...), quốc gia/vùng địa lý, độ tuổi/giới tính hoặc Advantage+ | Đúng thuật toán phân phối, tránh đốt tiền sai tệp |
| **Creative & Đích đến** | Landing Page URL (kèm chuẩn UTM), nội dung text/headline/CTA, file ảnh/video hoặc Post ID sẵn có | Kiểm tra trang đích trước (`scan_web`), tránh lỗi link hoặc từ chối duyệt |
| **Xác nhận vận hành** | Đồng ý nguyên tắc tạo mới ở trạng thái `PAUSED`, cooldown `48h`, giới hạn sửa ngân sách `<=20%` mỗi lần | Khóa điều kiện `approved_by_user=True` trong `mcp_guard` |

### 2. Vai trò của Product OS Agent trong quá trình Set Ads
1. **Pre-flight Intake & Kiểm tra trang đích:** Hỏi đủ 5 nhóm thông tin trên, chạy `scan_web.py` kiểm tra Landing Page (tốc độ, HTTP 200, tracking Pixel/GA4) trước khi cho phép dựng Ads.
2. **Kiểm toán lịch sử (Baseline):** Gọi `query_ads()` + `query_commerce()` đối chiếu `platform_roas` vs `true_blended_roas` từ dữ liệu cũ để đặt mốc kỳ vọng thực tế, không đặt target ảo.
3. **Chốt chặn Guard & Dựng bản nháp `PAUSED`:** Gọi `check_ads_action_guard()` kiểm tra policy, cooldown 48h và giới hạn ngân sách `<=20%`; chỉ dựng cấu trúc `Campaign -> Ad Set -> Ad` ở trạng thái **`PAUSED`** (không tự ý bật `ACTIVE`).
4. **Trình duyệt & Ghi sổ cái quyết định:** Xuất bản tóm tắt bản nháp cho khách hàng tự bấm bật trong Meta Ads Manager, đồng thời gọi `log_decision()` ghi lại `baseline_val`, `target_val`, `review_date` (+7 ngày).
5. **Hậu kiểm trong Loop (Post-launch):** Tự động kéo `ingest meta-ads` đối soát với `fact_commerce_daily` sau 7 ngày, cảnh báo Creative Fatigue / lệch ROAS và bảo vệ Learning Phase (chặn sửa liên tiếp trong 48h).
