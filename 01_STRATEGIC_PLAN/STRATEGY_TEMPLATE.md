# KẾ HOẠCH CHIẾN LƯỢC & MỤC TIÊU (STRATEGY TEMPLATE)

> Cập nhật: 2026-12-01 | Copy file này thành `STRATEGY_<NĂM>.md` khi instantiate cho dự án cụ thể.
> Điền số liệu thật từ config.yaml và dữ liệu Data Mart - không để placeholder.

## 1. TẦM NHÌN & SỨ MỆNH

- **Sứ mệnh cốt lõi:** [Sản phẩm này tồn tại để làm gì cho người dùng? - 1-2 câu]
- **Mục tiêu kinh doanh cốt lõi (North Star):** [Chỉ số chính - ví dụ: X người dùng hoạt động tạo giá trị/tháng, Y giao dịch/tháng]
  - Baseline hiện tại: [số]
  - Target cuối kỳ: [số]
  - Nguồn đo: [bảng/view trong analytics.sqlite]

---

## 2. BỘ MỤC TIÊU & KẾT QUẢ THEN CHỐT (OKRS)

### Mục tiêu 1: [Tên mục tiêu - gắn 1 tầng phễu hoặc 1 vấn đề cốt lõi]
- **KR 1.1:** [Chỉ số] từ [baseline] lên [target] vào [thời điểm].
- **KR 1.2:** [Chỉ số] không vượt quá [ngưỡng guardrail].
- **KR 1.3:** [Chỉ số chất lượng/trải nghiệm].

### Mục tiêu 2: [Nguồn tăng trưởng / acquisition]
- **KR 2.1:** [Chỉ số traffic/nguồn người dùng].
- **KR 2.2:** [Số lượng kênh/sáng kiến mới].
- **KR 2.3:** [Mục tiêu hiện diện/kênh đặc thù của domain].

### Mục tiêu 3: [Giữ chân / chất lượng]
- **KR 3.1:** [Retention/engagement metric].
- **KR 3.2:** [Cơ chế cải thiện chất lượng người dùng].

---

## 3. NGUYÊN TẮC ƯU TIÊN NGUỒN LỰC

Tham chiếu `02_FRAMEWORKS/four_zones_matrix.md` và `00_HARNESS_CORE/GROWTH_PRINCIPLES.md`:

| Vùng | Đầu việc dự kiến trong kỳ |
|---|---|
| Nền tảng | [Ổn định, bảo mật, hiệu năng] |
| Chuyển đổi | [Tối ưu phễu, A/B test] |
| Ươm mầm | [Thử nghiệm từ incubator_backlog.md] |
| Thu hoạch | [Bảo trì tối thiểu] |

## 4. KPI REVIEW CADENCE

- **Hàng tuần:** funnel CVR từng bước, anomaly check.
- **Hàng tháng:** North Star vs target, decision_audit_trail đối soát.
- **Hàng quý:** SoV/benchmark, đánh giá lại 4 Zones, prune hoặc promote incubator ideas.
