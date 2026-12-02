# SỔ CÁI ƯƠM MẦM SÁNG KIẾN ĐỘT PHÁ (INCUBATOR BACKLOG SSOT)

> Cập nhật: 2026-12-01 | Tài liệu này là nơi lưu trữ tập trung các ý tưởng thử nghiệm mới lạ (Incubator Ideas) do Product Lead và Trợ lý Klaus đề xuất.  
> Mục tiêu: Chuyển dịch các ý tưởng đột phá thành các thử nghiệm khả thi (PoC) chạy thử trong 1-2 tuần, tránh thất lạc sau các cuộc thảo luận.

---

## TIÊU CHÍ ĐƯA VÀO VÙNG ƯƠM MẦM
1. **Tính mới (Novelty):** Chưa từng có đối thủ trực tiếp nào triển khai hoàn chỉnh.
2. **Gắn với mục tiêu lớn:** Giúp tăng tỷ lệ chuyển đổi hoặc mở rộng tệp người dùng tự nhiên.
3. **Thử nghiệm nhanh:** Có thể dựng bản thử nghiệm tương tác trong vòng 7-14 ngày.

---

## BẢNG THEO DÕI SÁNG KIẾN

| Mã ID | Tên Sáng Kiến | Mảng / Tính Năng | Giả Thuyết Cốt Lõi (Hypothesis) | Cơ Chế PoC Thử Nghiệm Nhanh | Chỉ Số Đo Lường (North Star) | Trạng Thái |
|---|---|---|---|---|---|---|
| **INC-001** | **Bảng tính tương tác không đăng nhập** | Chuyển đổi đầu phễu | Người dùng muốn thấy kết quả trước khi đưa ra thông tin cá nhân; việc mở thanh trượt tính toán tự do sẽ giữ chân khách lâu hơn gấp 2 lần. | Nhúng thanh trượt tính toán ở đầu trang, xuất mã QR lưu trạng thái kết quả. | Tỷ lệ chuyển đổi dùng thử (+25%) | Đang ươm mầm |
| **INC-002** | **Bộ phục hồi người dùng có ý định thoát** | Giữ chân & Thu hút | Phát hiện hành vi cuộn nhanh lên trên và di chuột về thanh đóng trình duyệt để hiển thị một ưu đãi tóm tắt 1 dòng. | Script theo dõi hướng di chuột và thời gian dừng trên trang. | Tỷ lệ giữ chân người dùng thoát (+15%) | Đang ươm mầm |
