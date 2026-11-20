# HỢP ĐỒNG BẰNG CHỨNG & KIỂM CHỨNG SỰ THẬT (EVIDENCE CONTRACT SSOT)

## 1. PHÂN TẦNG THÔNG TIN NGHIÊM NGẶT
Để chống bịa đặt (Anti-Hallucination), mọi nhận định trong hệ thống phải phân tách thành 3 tầng rõ ràng:

1. **Sự thật đo được (Fact):**
   - Là số liệu hoặc dữ kiện có thể truy vết chính xác về một file hoặc bảng cơ sở dữ liệu cụ thể (ví dụ: `fact_funnel_daily` ngày 2026-11-15 có 12,450 sessions).
   - Nếu không truy vết được nguồn ➔ Phải ghi rõ `[cần kiểm chứng]`, tuyệt đối không tự ý suy đoán con số.
2. **Suy luận logic (Inference):**
   - Là kết luận được rút ra từ phân tích sự thật (ví dụ: *"Doanh thu tăng 15% tương ứng với chiến dịch giảm giá ngày 11-11, suy luận rằng tính nhạy cảm về giá của người dùng là nguyên nhân chính"*).
   - Bắt buộc phải có cụm từ *"suy luận từ dữ kiện X"*.
3. **Đề xuất hành động (Recommendation):**
   - Là phương án giải quyết vấn đề dựa trên suy luận logic.
   - Phải nêu rõ giả định, chi phí đánh đổi và kỳ vọng đo lường.

---

## 2. NGUYÊN TẮC NHẤT QUÁN DỮ LIỆU
- Tổng các phần phải bằng tổng thể (ví dụ: tổng người dùng theo kênh phải khớp với tổng người dùng toàn hệ thống).
- Chênh lệch giữa các kỳ báo cáo phải được giải thích nguyên nhân.
- Khi hai nguồn dữ liệu có sự mâu thuẫn: phải lập tức báo cáo xung đột dữ liệu, cấm chọn lọc nguồn có lợi để bảo vệ luận điểm cá nhân.
