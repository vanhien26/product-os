# SỔ CÁI QUYẾT ĐỊNH CHIẾN LƯỢC & KIẾN TRÚC (DECISION LOG SSOT)

> Tài liệu này ghi lại các quyết định rẽ nhánh chiến lược và kiến trúc hệ thống quan trọng. Giúp đội ngũ hiểu rõ bối cảnh (Context) và lý do chọn phương án A, từ bỏ phương án B.

---

## BẢNG GHI NHẬN QUYẾT ĐỊNH

| Ngày | Mảng Sản Phẩm | Quyết Định Thực Hiện | Lý Do & Đánh Đổi (Rationale) | Người Quyết Định |
|---|---|---|---|---|
| **2026-11-20** | **Kiến trúc Quản trị / Product OS** | Áp dụng mô hình Local Data Mart bằng SQLite và phân tầng tri thức Markdown | Loại bỏ phụ thuộc vào các công cụ SaaS đắt đỏ, đảm bảo tốc độ tra cứu dưới 0.2 giây và bảo mật dữ liệu tuyệt đối trên máy cục bộ. | Product Lead |
| **2026-11-20** | **Quy chuẩn Tư duy / Agent** | Chuẩn hóa quy trình phản biện 3 tầng What-So What-Now What và kích hoạt Trợ lý Klaus | Ngăn chặn việc đưa ra báo cáo số liệu vô hồn và các tính năng thiếu tính khả thi; bắt buộc mọi đề xuất phải có bằng chứng đối chứng. | Product Lead |
