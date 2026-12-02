# TÀI LIỆU ĐẶC TẢ TÍNH NĂNG SẢN PHẨM (PRD MASTER TEMPLATE)

> Mã tài liệu: `PRD-[MÃ_TÍNH_NĂNG]`  
> Người phụ trách: `[Tên Product Lead]`  
> Vùng danh mục: `[Nền tảng / Chuyển đổi / Ươm mầm / Thu hoạch]`  
> Trạng thái: `[Bản thảo / Đang thẩm định / Đã duyệt / Đang triển khai]`

---

## 1. BỐI CẢNH & ĐỊNH KHUNG BÀI TOÁN (PROBLEM FRAMING)
- **Vấn đề thực tế của người dùng:** Người dùng đang gặp khó khăn gì? Bằng chứng từ phễu số liệu hoặc phản hồi khách hàng là gì?
- **Tại sao cần làm bây giờ:** Chi phí cơ hội nếu bỏ qua bài toán này?
- **Những việc KHÔNG làm trong đợt này (Out of Scope):** Giới hạn ranh giới để tránh phình to tính năng.

---

## 2. GIẢ THUYẾT & MỤC TIÊU ĐO LƯỜNG (HYPOTHESIS & OBJECTIVES)
- **Giả thuyết cốt lõi:** *"Chúng tôi tin rằng nếu cung cấp giải pháp [X] cho đối tượng [Y], thì họ sẽ thực hiện hành vi [Z], dẫn đến chỉ số [M] tăng trưởng [N]%"*.
- **Mục tiêu định lượng:**
  * Chỉ số chính (Primary Metric): Tỷ lệ chuyển đổi từ A sang B tăng từ [Mức cũ] lên [Mức mới].
  * Chỉ số bảo vệ (Guardrail Metric): Tỷ lệ lỗi kỹ thuật không vượt quá 0.1%, tỷ lệ huỷ không tăng.

---

## 3. KỊCH BẢN TRẢI NGHIỆM THỰC TẾ (USER EXPERIENCE & VISUAL FLOW)
*Mô tả bằng hình ảnh và hành vi cụ thể (người dùng chạm vào đâu, màn hình hiện ra cái gì).*

1. **Điểm chạm 1 (Discovery):** Người dùng nhìn thấy tính năng ở vị trí nào? (Ví dụ: Banner nổi ở trang chủ hoặc thẻ tiện ích trong bài viết).
2. **Điểm chạm 2 (Interaction):** Khi chạm vào, giao diện mở ra cái gì? Họ cần nhập bao nhiêu thông tin?
3. **Điểm chạm 3 (Completion):** Kết quả hiển thị ra sao? Mất bao nhiêu giây để nhận kết quả?

---

## 4. LUỒNG DỮ LIỆU & KIẾN TRÚC KỸ THUẬT (DATA & TECHNICAL SPECS)
- **Cơ sở dữ liệu:** Lưu trữ vào bảng nào? Cần thêm trường dữ liệu nào mới?
- **API & Tích hợp:** Gọi các dịch vụ nào? Xử lý thế nào khi hệ thống bị mất mạng hoặc phản hồi chậm?
- **Đo lường sự kiện (Event Tracking):**
  * Tên sự kiện khi xem trang: `view_[feature_name]`
  * Tên sự kiện khi tương tác: `click_[button_name]`
  * Tên sự kiện khi hoàn tất: `complete_[action_name]`

---

## 5. ĐÁNH GIÁ RỦI RO & PHƯƠNG ÁN DỰ PHÒNG (RISKS & MITIGATIONS)

| Rủi ro tiềm ẩn | Mức độ ảnh hưởng | Giải pháp ngăn chặn / Kế hoạch dự phòng |
|---|---|---|
| Người dùng bỏ cuộc ở bước nhập liệu | Cao | Cho phép lưu tạm trạng thái hoặc tự động điền sẵn thông tin |
| Hệ thống backend bị chậm vào giờ cao điểm | Trung bình | Bổ sung bộ nhớ đệm (Cache) và hiển thị thanh chờ thân thiện |

---

## 6. LỘ TRÌNH TRIỂN KHAI & TIÊU CHÍ DỪNG THỬ NGHIỆM (ROLLOUT & KILL CRITERIA)
- **Thử nghiệm nội bộ (Alpha):** Đội ngũ hoàn tất UAT và đánh giá chất lượng trong 3 ngày.
- **Thử nghiệm nhóm nhỏ (Beta A/B Test):** Mở cho 10% người dùng trong 14 ngày.
- **Tiêu chí dừng thử nghiệm (Kill Criteria):** Nếu sau 14 ngày tỷ lệ chuyển đổi không tăng tối thiểu 10% hoặc tỷ lệ phàn nàn tăng trên 2%, tính năng sẽ được gỡ bỏ ngay lập tức để chuyển hướng giải pháp khác.
