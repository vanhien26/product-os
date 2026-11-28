# SỔ CÁI QUYẾT ĐỊNH CHIẾN LƯỢC & KIẾN TRÚC (DECISION LOG)

> Tài liệu này ghi lại các quyết định rẽ nhánh chiến lược và kiến trúc hệ thống quan trọng. Giúp đội ngũ hiểu rõ bối cảnh (Context) và lý do chọn phương án A, từ bỏ phương án B.

## RANH GIỚI VỚI DECISION AUDIT TRAIL (SSOT PHÂN VAI)

Hệ thống có 2 lớp ghi quyết định, phân vai rõ ràng - KHÔNG trùng lặp:

| Lớp | Nơi lưu | Vai trò | Ai ghi |
|---|---|---|---|
| **Narrative log** (file này) | `decision_log.md` | Bối cảnh, rationale, đánh đổi của MỌI quyết định chiến lược/kiến trúc | Ghi tay khi chốt quyết định |
| **Audit trail** (định lượng) | `decision_audit_trail` trong `analytics.sqlite` | Đối soát outcome sau 14-30 ngày cho quyết định CÓ chỉ số đo được | `scripts/track_decisions.py --add` |

**Quy tắc bắt buộc:**
- Quyết định có metric đo được (CVR, retention, revenue...) phải ghi CẢ HAI nơi: narrative đầy đủ ở file này + `--add` vào audit trail để closed-loop.
- Quyết định thuần định tính (kiến trúc, quy trình, không có chỉ số) chỉ cần file này.
- Tra cứu trạng thái đối soát: `./.venv/bin/python scripts/track_decisions.py --list` / `--audit`.

---

## BẢNG GHI NHẬN QUYẾT ĐỊNH

| Ngày | Mảng Sản Phẩm | Quyết Định Thực Hiện | Lý Do & Đánh Đổi (Rationale) | Người Quyết Định |
|---|---|---|---|---|
| **2026-11-20** | **Kiến trúc Quản trị / Product OS** | Áp dụng mô hình Local Data Mart bằng SQLite và phân tầng tri thức Markdown | Loại bỏ phụ thuộc vào các công cụ SaaS đắt đỏ, đảm bảo tốc độ tra cứu dưới 0.2 giây và bảo mật dữ liệu tuyệt đối trên máy cục bộ. | Product Lead |
| **2026-11-20** | **Quy chuẩn Tư duy / Agent** | Chuẩn hóa quy trình phản biện 3 tầng What-So What-Now What và kích hoạt Trợ lý Klaus | Ngăn chặn việc đưa ra báo cáo số liệu vô hồn và các tính năng thiếu tính khả thi; bắt buộc mọi đề xuất phải có bằng chứng đối chứng. | Product Lead |
| **2026-11-23** | **Kiến trúc Quản trị / Product OS** | Đưa repo về trạng thái template gốc; xóa `STRATEGY_2027.md` khỏi worktree tại commit b130465 | Tách kernel khỏi instance; nội dung chiến lược cũ vẫn truy được trong git history (commit 9980ca2). Cần khôi phục nếu muốn tiếp tục kế hoạch 2027. | Product Lead |
