---
name: meta-ads-audit
description: Audit hiệu suất Meta Ads (Facebook/Instagram), đối soát Platform ROAS với True Blended ROAS từ Backend, phát hiện creative fatigue và bảo vệ Learning Phase. Trigger khi user hỏi "audit ads", "tại sao ROAS giảm", "tối ưu Meta Ads", "tăng hay giảm ngân sách ads", "creative fatigue".
---

# SKILL: META ADS AUDIT & ROAS TRUTH CHECK (/meta-ads-audit)

## 1. MỤC TIÊU
Đánh giá hiệu quả chi tiêu Meta Ads dựa trên dữ liệu thực thu từ Backend (`fact_commerce_daily`) và hành vi web (`fact_funnel_daily`), tránh tăng ngân sách dựa trên ROAS tự báo cáo của Pixel và không phá Learning Phase.

---

## 2. NGUYÊN TẮC BẮT BUỘC

- **Kiểm tra nguồn dữ liệu trước:** Phải gọi `check_dataset` (hoặc `--check-dataset`). Nếu `dataset_mode != 'real'` hoặc `fact_ads_daily = 0`, dừng phân tích và yêu cầu nạp dữ liệu thật.
- **Đối soát tiền tệ & múi giờ:** Chỉ so sánh trực tiếp `ads_reported_revenue` với `backend_revenue` khi cùng đơn vị tiền tệ (`currency`). Nếu khác đơn vị (ví dụ USD vs VND), phải quy đổi rõ tỷ giá tham chiếu trước khi tính ROAS.
- **Không phá Learning Phase:** Không đề xuất tăng/giảm ngân sách hoặc đổi targeting quá 20% khi Ad Set đang trong Learning Phase (chưa đạt đủ ~50 sự kiện chuyển đổi/tuần) trừ trường hợp lỗ nặng vượt ngưỡng CPA trần đã cấu hình trong `packs/meta-ads/benchmarks.yaml`.
- **Execution an toàn:** Mọi campaign/ad set tạo mới phải ở trạng thái `PAUSED`. Mọi đề xuất điều chỉnh ngân sách phải ghi vào `decision_audit_trail` (`log_decision`) kèm `review_date` tối thiểu 7 ngày sau.

---

## 3. QUY TRÌNH AUDIT 4 BƯỚC

### Bước 1 - Kiểm tra dữ liệu & cấu hình ngưỡng
1. Đọc `packs/meta-ads/benchmarks.yaml` để lấy ngưỡng mục tiêu của dự án (`target_blended_roas`, `max_cpa`, `max_frequency`, `over_attribution_ratio`). Nếu các giá trị còn `null`, hỏi người dùng xác nhận trước khi kết luận "tốt" hay "xấu".
2. Gọi MCP tool `query_ads()` (hoặc truy vấn `v_ads_blended_roas` và `fact_ads_daily`).

### Bước 2 - Đối soát Truth Audit (Platform ROAS vs True Blended ROAS)
- So sánh `platform_roas` (Meta báo cáo) với `true_blended_roas` (`backend_revenue / ad_spend`) trên cửa sổ 7 ngày gần nhất (tránh nhiễu đơn lẻ theo từng ngày).
- Nếu `fact_commerce_daily` có `0` dòng: ghi nhận rõ **chưa có doanh thu Backend để đối soát**, chỉ được đánh giá chi phí bề mặt (CPC, CPM, CTR) và không kết luận ROAS thật.
- Nếu `platform_roas / true_blended_roas > over_attribution_ratio`: gắn cờ **Over-Attributed** để kiểm tra lại CAPI/Pixel deduplication trước khi tăng ngân sách.

### Bước 3 - Chẩn đoán điểm nghẽn theo tầng
Kiểm tra lần lượt theo thứ tự:
1. **Tracking & CAPI:** Lượng `reported_conversions` lệch lớn so với `backend_orders` hoặc GA4 `step_3_conversions`.
2. **Creative Fatigue:** CTR giảm dần qua các ngày trong khi Frequency tăng vượt ngưỡng `max_frequency` trong `benchmarks.yaml`.
3. **Budget & Learning Phase:** Ad Set vừa chỉnh sửa trong 48 giờ gần nhất hoặc số conversion/tuần thấp hơn `min_weekly_conversions_for_learning`.
4. **Placement / Breakdown:** Nếu có tách breakdown `publisher_platform` (Facebook vs Instagram vs Audience Network), lưu ý **không cộng trực tiếp `reach`** giữa các nền tảng.

### Bước 4 - Đề xuất hành động & Ghi sổ cái quyết định
Trình bày theo đúng cấu trúc `What -> So What -> Now What`, tối đa 3 hành động cụ thể, và gọi `log_decision` (hoặc `product-os decide --add`) lưu `baseline_val`, `target_val`, `review_date` (tối thiểu +7 ngày).
