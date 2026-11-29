# SYNTHETIC EXAMPLE

This report uses a fictional website and generated HTML. It is not a scan of a real business.

# Review website sau onboarding

- Website: https://example.test/
- Scan lúc: 2026-11-29T00:00:00+00:00
- Độ phủ: 3/10 trang trong giới hạn; 0 URL còn chờ; 2 URL thấy trong sitemap.
- Phạm vi: HTML/HTTP công khai. Kết luận nội dung, E-E-A-T và CRO cần review bổ sung.

## What: Phát hiện kỹ thuật

- **http_error: 1 URL trong mẫu scan.** HTTP 404 Ví dụ: https://example.test/retired. Hướng sửa: Sửa URL hoặc khôi phục trang; cập nhật liên kết trỏ tới trang.
- **thin_content: 2 URL trong mẫu scan.** Chỉ ~14 từ nội bản Ví dụ: https://example.test/. Hướng sửa: Kiểm tra trang có đủ nội dung trả lời intent không; có thể là template rỗng.
- **missing_favicon: 2 URL trong mẫu scan.** Không có favicon Ví dụ: https://example.test/. Hướng sửa: Thêm link rel=icon.
- **missing_security_headers: 2 URL trong mẫu scan.** Thiếu header: HSTS, CSP, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy Ví dụ: https://example.test/. Hướng sửa: Cân nhắc thêm security headers (HSTS, CSP, X-Content-Type-Options...) ở tầng server/CDN.
- **x_robots_noindex: 1 URL trong mẫu scan.** X-Robots-Tag: noindex Ví dụ: https://example.test/pricing. Hướng sửa: Xác nhận chủ đích chặn index ở HTTP header.
- **missing_llms_txt: 1 URL trong mẫu scan.** /llms.txt trả HTTP 404 Ví dụ: https://example.test/. Hướng sửa: llms.txt là gợi ý (không bắt buộc) giúp AI crawler hiểu site - cân nhắc thêm nếu định hướng GEO.

## So What: Trang và nhóm nội dung cần xem

- GSC: No GSC data connected. Chưa thể dùng traffic tìm kiếm để xếp thứ tự sửa.
- Nhóm URL trong mẫu: home (1), pricing (1). Đây là nhóm theo đường dẫn, chưa phải topic cluster được xác nhận.
- AI citation: No AI citation data connected. Citation và AI referral là hai phép đo khác nhau.

## Now What: Review và sửa theo từng luồng

1. **Technical audit và revamp:** Sửa lỗi HTTP và link trên URL quan trọng, kiểm tra lại robots, noindex, canonical, duplicate title. Trước khi sửa nhiều trang, xác định lỗi đến từ template, CMS hay từng bài.
2. **Content và topical authority:** Với từng nhóm URL, đối chiếu query GSC, intent và nội dung thực tế. Chọn trang trụ cột, trang hỗ trợ và liên kết nội bộ dựa trên câu hỏi người dùng; không suy ra topic gap chỉ từ đường dẫn.
3. **E-E-A-T:** Review tác giả, nguồn, ngày cập nhật, độ chính xác của claim và cách nội dung được tạo. Với chủ đề sức khỏe, tài chính hoặc an toàn, cần người có chuyên môn xác nhận.
4. **Web tactics và CRO:** Kiểm tra bước tiếp theo trên trang, CTA, biểu mẫu và event tương ứng trong GA4. Data mart hiện không map GA4 landing URL với feature, nên chưa thể kết luận tác động chuyển đổi từ scan này.
5. **Đối soát:** Scan lại URL sau khi sửa, theo dõi GSC/GA4 cùng kỳ so sánh và ghi kết quả vào decision log.

## Quy tắc quyết định

Chọn tối đa ba việc đầu tiên khi đã có bằng chứng về trang bị ảnh hưởng, nhu cầu người dùng và khả năng sửa. Nếu thiếu GSC/GA4, ghi đây là thứ tự kiểm tra kỹ thuật, không phải dự báo tăng trưởng. Xem `packs/web-analytics/seo_geo_review.md` để review chi tiết.
