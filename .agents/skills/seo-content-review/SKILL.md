---
name: seo-content-review
description: Review content theo intent, E-E-A-T, topical authority - brief sửa trang, phát hiện content gap, đề xuất cấu trúc bài. Trigger khi user hỏi "review content", "content có chuẩn không", "thiếu chủ đề gì", "E-E-A-T", "topical authority", "viết lại trang".
---

# SKILL: SEO CONTENT & TOPICAL AUTHORITY REVIEW (/seo-content-review)

## 1. MỤC TIÊU
Đánh giá nội dung theo intent người dùng + E-E-A-T, đề xuất sửa cụ thể
theo trang - không viết chung chung "cần content tốt hơn".

---

## 2. NGUYÊN TẮC

- Intent trước, keyword sau: trang trả lời câu hỏi gì, hay giúp làm tác vụ gì.
- E-E-A-T với nội dung YMYL (tài chính, sức khỏe): claim phải có nguồn,
  tác giả/chuyên môn rõ, ngày cập nhật - không tự bịa tác giả.
- Topical authority = phủ chủ đề bằng các trang có lý do tồn tại,
  KHÔNG phải nhồi số lượng trang cùng query.
- Mọi đề xuất gắn URL + query GSC + bằng chứng trên trang.

---

## 3. QUY TRÌNH

### Bước 1 - Lấy dữ liệu
```bash
./.venv/bin/python scripts/query_analytics.py --sql "SELECT keyword, clicks, impressions, position FROM fact_search_daily ORDER BY impressions DESC LIMIT 50"
# hoặc MCP: query_search(limit=50)
./.venv/bin/python scripts/scan_web.py --url <URL>   # lấy H1/word count/structure mẫu
```

### Bước 2 - Map query -> trang -> intent
Với mỗi cụm query quan trọng:
- Query này informational / commercial / transactional?
- Trang hiện có trả lời đúng intent đó không (đọc title, H1, đoạn đầu)?
- Có trang nào khác cùng nhắm query này không (duplicate intent)?

### Bước 3 - Chấm E-E-A-T trên trang mẫu
- Tác giả/người chịu trách nhiệm có tên, vai trò, chuyên môn không?
- Claim quan trọng (số liệu, khuyến nghị) có nguồn/link tham khảo không?
- Ngày publish/update có hiển thị? Nội dung có lỗi thời không?
- Trang có contact/about đủ để user tin không?

### Bước 4 - Topical map
- Nhóm query theo chủ đề (từ dim_search_demand + GSC).
- Xác định trang trụ cột (pillar) và trang hỗ trợ (cluster) theo URL thật.
- Phát hiện: nhiều trang cùng intent / chủ đề thiếu trang trả lời /
  trang cluster không link về pillar.

### Bước 5 - Output brief từng trang
Format mỗi trang:
```
URL: ...
Intent hiện tại vs intent query đòi hỏi:
Thiếu/sai: (cụ thể - section nào, claim nào, nguồn nào)
Đề xuất: title/H1/structure/đoạn cần thêm-bỏ, internal links
Verify: query GSC kỳ sau, vị trí, CTR
```
Tối đa 3 trang ưu tiên đầu tiên, xếp theo impressions×vị trí cơ hội.

## 4. OUTPUT
What (trạng thái content theo cụm) -> So What (ảnh hưởng demand/chuyển đổi)
-> Now What (brief sửa + owner + verify). Ghi vào decision log nếu có thay đổi lớn.
