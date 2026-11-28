# TỪ ĐIỂN NGỮ NGHĨA DỮ LIỆU & ĐỊNH NGHĨA CHỈ SỐ (DATA DICTIONARY SSOT)

## 1. CÔNG THỨC TÍNH TOÁN CỐT LÕI
- **Tỷ lệ Tương tác (Engagement Rate):**
  $$\text{Engagement CVR} = \frac{\text{step\_2\_engagements}}{\text{step\_1\_visits}} \times 100\%$$
- **Tỷ lệ Chuyển đổi Hành động (Conversion Rate):**
  $$\text{Conversion CVR} = \frac{\text{step\_3\_conversions}}{\text{step\_2\_engagements}} \times 100\%$$
- **Tỷ lệ Chuyển đổi Toàn Phễu (End-to-End CVR):**
  $$\text{End-to-End CVR} = \frac{\text{step\_3\_conversions}}{\text{step\_1\_visits}} \times 100\%$$
- **Doanh thu trung bình trên mỗi lượt chuyển đổi (AOV):**
  $$\text{Average Order Value} = \frac{\text{revenue\_vnd}}{\text{step\_4\_value\_events}}$$

## 1b. CHỈ SỐ SEARCH DEMAND (WEB - NGUỒN GSC)

Áp dụng khi dự án web có organic search; dữ liệu nạp qua `packs/web-analytics/ingest_gsc_csv.py` vào `fact_search_daily`.

| Chỉ số | Định nghĩa | Nguồn |
|---|---|---|
| Clicks | Số click từ kết quả tìm kiếm tự nhiên | GSC export |
| Impressions | Số lần URL hiển thị trong kết quả tìm kiếm | GSC export |
| CTR | Clicks / Impressions | GSC export, chuẩn hóa về phần trăm (0-100); xem `meta.gsc_ctr_unit` |
| Position | Thứ hạng trung bình của URL cho query | GSC export |

Nguyên tắc: CTR và Position là chỉ số TƯƠNG ĐỐI - luôn so sánh cùng kỳ, cùng nhóm keyword. Tuyệt đối không trích số tuyệt đối của GSC làm "traffic" - traffic chuẩn lấy từ GA4.

## 1d. AI CITATION (BING VÀ CLARITY)

`fact_ai_citations` lưu số citation theo `source`, `period_start`, `period_end`, `report_view` và URL hoặc grounding query. `source` gồm `bing_ai_performance` và `clarity_ai_visibility`. `report_view=page` có URL; `report_view=query` có grounding query. Một citation có thể xuất hiện ở cả hai view, nên không cộng hai view. Không cộng hai nguồn vì phạm vi đo có thể giao nhau.

Chỉ so sánh cùng nguồn, cùng view và kỳ tương ứng. Nêu rõ baseline, độ mới dữ liệu và phạm vi của nguồn. Khi chưa kết nối hoặc chưa xác minh nguồn, ghi "chưa kết nối", không ghi 0. Citation khác với AI referral session trong Clarity AIPlatform và conversion trong GA4 hoặc backend. Xem `packs/web-analytics/ai_citations.md` để biết điều kiện và giới hạn từng nguồn.

## 1c. SỔ CÁI QUYẾT ĐỊNH (DECISION AUDIT TRAIL)

Bảng `decision_audit_trail` lưu baseline, target, actual và `metric_direction`:

- `metric_direction = 'higher'`: chỉ số càng cao càng tốt (CVR, revenue, traffic).
- `metric_direction = 'lower'`: chỉ số càng thấp càng tốt (CPA, position, error rate).
- `actual_val` chỉ được ghi khi chạy `track_decisions.py --audit`; lúc tạo quyết định để NULL.
- Quyết định quá hạn mà metric_sql không trả về số sẽ chuyển `NO_DATA`, không tự coi là đạt.

---

## 2. QUY CHUẨN ĐẶT TÊN BẢNG & TRƯỜNG DỮ LIỆU
- Bảng tiền tố `dim_`: Chứa thông tin mô tả thực thể (tính năng, từ khóa, người dùng).
- Bảng tiền tố `fact_`: Chứa số liệu định lượng ghi nhận theo thời gian (ngày, giờ, phiên giao dịch).
- View tiền tố `v_`: Chứa các bảng ảo đã tính toán sẵn công thức để truy vấn nhanh.
