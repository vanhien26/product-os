---
name: seo-cro-review
description: Review chuyển đổi trên web - CTA, funnel web-to-app, landing page, event tracking, điểm rớt phễu. Trigger khi user hỏi "tại sao CVR thấp", "tối ưu chuyển đổi", "CTA", "landing page", "funnel web", "CRO", "web tactics".
---

# SKILL: CRO & WEB TACTICS REVIEW (/seo-cro-review)

## 1. MỤC TIÊU
Tìm điểm rớt trong phễu web -> app và đề xuất thử nghiệm chuyển đổi nhỏ,
đo được, có guardrail - không đề xuất redesign mò.

---

## 2. NGUYÊN TẮC

- CRO bắt đầu từ data funnel, không từ cảm tính "nút màu đẹp hơn".
- Mỗi thử nghiệm: 1 giả thuyết, 1 biến, chỉ số đo trước/sau, guardrail
  (không làm hỏng metric khác).
- Tracking phải đúng trước khi tối ưu: event sai = kết luận sai.
- Web tactics (điều hướng, internal links, form, mobile) khác CRO
  (đo hành vi chuyển đổi) - xác định đúng bài toán trước.

---

## 3. QUY TRÌNH

### Bước 1 - Đọc funnel thật
```bash
./.venv/bin/python scripts/query_analytics.py --summary
./.venv/bin/python scripts/query_analytics.py --funnel <feature_id>
# MCP: query_funnel_summary, product_os_status (check dataset_mode=real!)
```
Xác định bước nào rớt nhiều nhất (visits -> engagements -> conversions -> value).

### Bước 2 - Đối chiếu tracking
- Event map `packs/web-analytics/ga4_event_map.yaml` có khớp funnel kinh doanh không?
- GTM export -> `ingest_gtm_export.py` có event nào fire mà không map?
- Metric trộn đơn vị (sessions vs eventCount) làm CVR >100%? Kiểm tra cảnh báo adapter.

### Bước 3 - Review trang đích (kết hợp scan)
```bash
./.venv/bin/python scripts/scan_web.py --url <URL>
```
Trên trang quan trọng, check thủ công:
- CTA có dẫn đúng bước tiếp theo funnel không (onelink/app store/signup)?
- Form có quá nhiều field? Validation rõ ràng?
- Mobile: CTA có trong tầm tay, tap target đủ lớn?
- Social proof/trust signal ở điểm quyết định?
- Exit intent: trang có đường thoát không liên quan (link rời funnel)?

### Bước 4 - Đề xuất thử nghiệm
Mỗi đề xuất theo format:
```
Giả thuyết: "Nếu <thay đổi> thì <metric> sẽ <tăng/giảm> vì <lý do>"
Biến duy nhất: ...
Chỉ số chính: ... (ví dụ step_2->step_3 CVR)
Guardrail: ... (không làm giảm X)
Cách đo: ingest GA4 sau N ngày, so baseline
```
Tối đa 3 thử nghiệm, ưu tiên theo điểm rớt lớn nhất × effort nhỏ nhất.

### Bước 5 - Đóng vòng
Sau khi chạy thử nghiệm: `track_decisions.py` log baseline/target/review_date,
đối soát đúng kỳ, ghi actual_val. Kết quả xấu cũng là dữ liệu - ghi lại.

## 4. OUTPUT
What (CVR từng bước vs kỳ trước) -> So What (điểm rớt tốn bao nhiêu users/revenue)
-> Now What (thử nghiệm cụ thể + owner + hạn đo).
