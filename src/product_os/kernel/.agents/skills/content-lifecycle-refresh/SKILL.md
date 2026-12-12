---
name: content-lifecycle-refresh
description: Quy trình quản trị vòng đời nội dung sau xuất bản (Scale - Refresh - Merge - Prune) dựa trên dữ liệu Google Search Console và chuyển đổi Web-to-App. Trigger khi user hỏi "refresh bài cũ", "cập nhật content", "xử lý cannibalization", "tối ưu bài hạng 4-20", "prune URL", hoặc "content lifecycle".
---

# CONTENT LIFECYCLE REFRESH (SCALE - REFRESH - MERGE - PRUNE)

## 1. MỤC TIÊU & PHẠM VI

Skill này chuẩn hóa quy trình đánh giá và hành động định kỳ cho các URL đã xuất bản trên Website, giúp:
1. Đẩy các từ khóa đang ở vùng tiệm cận (hạng 4-20) vào Top 1-3 để tối đa hóa Organic Traffic.
2. Chấm dứt tình trạng tự ăn thịt từ khóa (Keyword Cannibalization) giữa các URL trùng ý định.
3. Loại bỏ hoặc gộp các trang mỏng, không có traffic để bảo toàn Crawl Budget và điểm uy tín tên miền (Topical Authority).

---

## 2. NGUỒN DỮ LIỆU ĐẦU VÀO (SSOT)

Trước khi phân loại URL, bắt buộc chạy hoặc trích xuất dữ liệu từ [gsc_growth.py](file:///Users/hienhv/HienHv/Klaus/product_os/src/product_os/gsc_growth.py):
- `find_seo_cannibalization`: Lấy danh sách từ khóa có từ 2 URL trở lên cùng nhận impressions/clicks.
- `find_striking_distance`: Lấy danh sách từ khóa đang ở vị trí 4-20, impressions cao nhưng CTR thấp hơn kỳ vọng.
- Dữ liệu hiệu suất URL theo kỳ (Clicks, Impressions, CTR, Position, và tỷ lệ chuyển đổi Web-to-App nếu có).

---

## 3. MA TRẬN PHÂN LOẠI 4 NHÓM HÀNH ĐỘNG

Mỗi URL được rà soát sẽ rơi vào đúng 1 trong 4 nhóm xử lý sau:

### Nhóm 1: SCALE (Đẩy top và mở rộng)
- **Điều kiện nhận diện:** Từ khóa chính đang ở hạng 4-10, impressions cao hoặc tăng trưởng tốt, nhưng chưa đạt Top 1-3.
- **Hành động thực thi:**
  1. Bổ sung các phần nội dung còn thiếu so với đối thủ Top 3 (dựa trên `seo-content-review`).
  2. Chèn thêm các câu hỏi phụ (PAA / FAQ) và thực thể (Entities) liên quan để tăng độ phủ ngữ nghĩa.
  3. Bơm thêm 3-5 Internal Link từ các bài viết cùng cụm chủ đề (Cluster) trỏ về với Anchor Text tự nhiên.
  4. Tối ưu lại thẻ Title và Meta Description để kéo CTR tăng thêm tối thiểu 1-2%.

### Nhóm 2: REFRESH (Làm mới nội dung suy giảm)
- **Điều kiện nhận diện:** Lượng truy cập (Clicks) hoặc thứ hạng giảm trên 20% so với kỳ trước, hoặc nội dung chứa thông tin/năm đã lỗi thời.
- **Hành động thực thi:**
  1. Cập nhật số liệu, chính sách, bảng giá và mốc thời gian mới nhất.
  2. Viết lại đoạn mở đầu theo nguyên tắc Answer-First (trả lời thẳng vào câu hỏi trong 2-3 câu đầu) để tối ưu cho cả Featured Snippet và AI Search (GEO).
  3. Kiểm tra lại vị trí và thông điệp của nút chuyển đổi Web-to-App (CTA / Widget / Deeplink).
  4. Cập nhật ngày chỉnh sửa (`dateModified` trong Schema) sau khi xuất bản lại.

### Nhóm 3: MERGE (Gộp URL trùng lặp)
- **Điều kiện nhận diện:** Xuất hiện trong kết quả `find_seo_cannibalization` (từ 2 URL trở lên cùng tranh 1 từ khóa/ý định tìm kiếm).
- **Hành động thực thi:**
  1. Chọn 1 URL chính (Canonical URL) dựa trên: lịch sử traffic cao hơn, backlink tốt hơn, hoặc cấu trúc URL ngắn gọn chuẩn SEO hơn.
  2. Chuyển toàn bộ các đoạn nội dung giá trị từ các URL phụ sang URL chính.
  3. Thiết lập chuyển hướng **301 Redirect** từ các URL phụ về URL chính.
  4. Rà soát và cập nhật lại toàn bộ Internal Link nội bộ đang trỏ về URL phụ sang URL chính.

### Nhóm 4: PRUNE (Cắt tỉa trang rác / trang mỏng)
- **Điều kiện nhận diện:** URL đã xuất bản trên 6 tháng nhưng có 0 Clicks (hoặc Impressions < 50/tháng), không có backlink chất lượng, và không có giá trị chuyển đổi.
- **Hành động thực thi:**
  1. Nếu nội dung có liên quan đến một chủ đề lớn hơn: Gộp vào bài Pillar và Redirect 301.
  2. Nếu nội dung hoàn toàn lỗi thời (sự kiện đã qua, chương trình đã đóng vĩnh viễn): Gắn thẻ `noindex` hoặc trả mã trạng thái `410 Gone` / Redirect 301 về trang danh mục cha gần nhất.

---

## 4. ĐỊNH DẠNG ĐẦU RA BẮT BUỘC (ACTION TABLE)

Mọi phiên rà soát `content-lifecycle-refresh` phải xuất ra bảng kế hoạch hành động 7 cột:

| STT | URL Hiện Tại | Nhóm Hành Động (Scale/Refresh/Merge/Prune) | Dữ Liệu Quy Chiếu (Hạng / Clicks / Impressions) | Nguyên Nhân Cốt Lõi | Việc Cần Làm Cụ Thể | URL Đích (Nếu Merge/Redirect) |
|---|---|---|---|---|---|---|

---

## 5. NGUYÊN TẮC KIỂM SOÁT RỦI RO

1. **Không xóa mù quáng:** Tuyệt đối không xóa hoặc Redirect 301 một URL khi chưa kiểm tra dữ liệu backlink và chuyển đổi thực tế của URL đó.
2. **Giữ nguyên URL đang thắng:** Nếu một URL đang ở Top 1-3 và giữ ổn định traffic, không sửa cấu trúc URL (slug) và không thay đổi toàn bộ khung bài viết.
3. **Đo lường hậu kiểm:** Sau khi thực hiện Scale, Refresh hoặc Merge, ghi nhận mốc thời gian để đối chiếu lại thứ hạng và Clicks sau 14-28 ngày.
