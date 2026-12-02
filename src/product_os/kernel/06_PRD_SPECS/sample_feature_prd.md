# TÀI LIỆU ĐẶC TẢ TÍNH NĂNG MẪU: BỘ TÍNH TOÁN NHANH TRỰC QUAN (SAMPLE PRD)

> Mã tài liệu: `PRD-CALC-001`  
> Người phụ trách: `Product Lead`  
> Vùng danh mục: `Vùng Chuyển đổi (Transformation Zone)`  
> Trạng thái: `Đã duyệt`

---

## 1. BỐI CẢNH & VẤN ĐỀ
- **Vấn đề thực tế:** 68% người dùng ghé thăm trang giới thiệu sản phẩm nhưng thoát trang trong 15 giây đầu tiên vì nội dung toàn chữ viết, không thấy ngay giá trị hoặc số tiền họ có thể tiết kiệm được.
- **Mục tiêu:** Cung cấp ngay một thanh trượt tính toán đơn giản ở đầu trang để người dùng chạm và thấy kết quả ngay tức thì mà không cần đăng nhập.

---

## 2. GIẢ THUYẾT & MỤC TIÊU ĐO LƯỜNG
- **Giả thuyết:** Nếu người dùng tự tay kéo thanh trượt chọn số lượng và thấy ngay số tiền tiết kiệm tương ứng, tỷ lệ nhấp nút "Dùng thử miễn phí" sẽ tăng từ 4.2% lên 8.5%.
- **Chỉ số bảo vệ:** Tốc độ tải trang trên thiết bị di động phải duy trì dưới 1.5 giây.

---

## 3. KỊCH BẢN TRẢI NGHIỆM THỰC TẾ
1. **Màn hình mở ra:** Người dùng thấy thanh trượt: *"Bạn có bao nhiêu thành viên?"* (Mặc định chọn 5).
2. **Hành động chạm:** Người dùng kéo sang 15 ➔ Số tiền hiển thị đổi màu xanh: *"Tiết kiệm 4,500,000 đ mỗi tháng"*.
3. **Nút kêu gọi:** Bên dưới hiện ngay nút to rõ ràng: *"Bắt đầu dùng thử miễn phí 14 ngày"* kèm dòng chú thích nhỏ: *"Không cần thẻ tín dụng"*.

---

## 4. LUỒNG DỮ LIỆU & ĐO LƯỜNG
- **Ghi nhận sự kiện:**
  * Sự kiện kéo thanh trượt: `event: interact_calculator` kèm thuộc tính `team_size`.
  * Sự kiện chạm nút dùng thử: `event: click_cta_trial` kèm thuộc tính `source: hero_calculator`.
