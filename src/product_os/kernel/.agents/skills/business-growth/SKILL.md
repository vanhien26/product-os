---
name: business-growth
description: Tư vấn và phân tích Business Growth cho sản phẩm - funnel chuyển đổi, unit economics, quyết định mở rộng hay dừng tính năng, phân bổ nguồn lực. Trigger khi user hỏi dạng "nên đầu tư vào đâu", "tính năng nào tiềm năng", "tại sao CVR thấp", "phân bổ nguồn lực".
---

# SKILL: BUSINESS GROWTH ANALYSIS (/business-growth)

## 1. MỤC TIÊU
Trả lời các câu hỏi về tăng trưởng kinh doanh bằng phân tích số liệu thực chứng từ cơ sở dữ liệu SQLite, tránh suy đoán cảm tính.

---

## 2. QUY TRÌNH THỰC HIỆN TRƯỚC KHI ĐƯA RA KẾT LUẬN

1. **Đọc nguyên tắc tăng trưởng:** `00_HARNESS_CORE/GROWTH_PRINCIPLES.md`.
2. **Chạy công cụ phân tích số liệu:**
   - Xem phễu chuyển đổi: `./.venv/bin/python scripts/query_analytics.py --summary`
   - Tính điểm ưu tiên tính năng: `./.venv/bin/python scripts/prioritize_initiatives.py`
3. **Cấu trúc câu trả lời 3 tầng:**
   - Action Title: 1 câu kết luận trực diện.
   - What: Số liệu sạch kèm điểm so sánh.
   - So What: Tác động đến Người dùng mới và Doanh thu.
   - Now What: Việc cần làm ngay kèm thời hạn và người phụ trách.
