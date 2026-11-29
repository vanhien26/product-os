# SYNTHETIC EXAMPLE

This report uses a fictional website and generated HTML. It is not a scan of a real business.

# Báo cáo technical audit website

- Website: https://example.test/
- Thời điểm UTC: 2026-11-29T00:00:00+00:00
- Trang đã quét: 3/10
- URL còn chờ: 0
- Click depth tối đa: 1
- Link ngoài phát hiện: 0
- Phạm vi: HTML và HTTP công khai; không đo Core Web Vitals, JavaScript, đăng nhập hoặc dữ liệu GA4/GSC

## Review SEO/GEO tiếp theo

Đối chiếu các phát hiện với `packs/web-analytics/seo_geo_review.md`.
Cần dữ liệu GSC/GA4 và review nội dung để xác định intent, tác động chuyển đổi và mức ưu tiên sửa.
JSON-LD hợp lệ không bảo đảm rich result hoặc AI citation.

## GEO signals

- `/llms.txt`: HTTP 404
- AI crawler `OAI-SearchBot` (search): allowed_or_unspecified
- AI crawler `Claude-SearchBot` (search): allowed_or_unspecified
- AI crawler `PerplexityBot` (search): allowed_or_unspecified
- AI crawler `GPTBot` (training): allowed_or_unspecified
- AI crawler `ClaudeBot` (training): allowed_or_unspecified
- AI crawler `Google-Extended` (training): allowed_or_unspecified
- AI crawler `Applebot-Extended` (training): allowed_or_unspecified
- AI crawler `CCBot` (training): allowed_or_unspecified
- AI crawler `Bytespider` (training): allowed_or_unspecified

## Phát hiện

### thin_content - https://example.test/

- Mức độ: medium
- Bằng chứng: Chỉ ~14 từ nội bản
- Hướng sửa: Kiểm tra trang có đủ nội dung trả lời intent không; có thể là template rỗng.

### missing_favicon - https://example.test/

- Mức độ: medium
- Bằng chứng: Không có favicon
- Hướng sửa: Thêm link rel=icon.

### missing_security_headers - https://example.test/

- Mức độ: low
- Bằng chứng: Thiếu header: HSTS, CSP, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy
- Hướng sửa: Cân nhắc thêm security headers (HSTS, CSP, X-Content-Type-Options...) ở tầng server/CDN.

### thin_content - https://example.test/pricing

- Mức độ: medium
- Bằng chứng: Chỉ ~10 từ nội bản
- Hướng sửa: Kiểm tra trang có đủ nội dung trả lời intent không; có thể là template rỗng.

### missing_favicon - https://example.test/pricing

- Mức độ: medium
- Bằng chứng: Không có favicon
- Hướng sửa: Thêm link rel=icon.

### x_robots_noindex - https://example.test/pricing

- Mức độ: review
- Bằng chứng: X-Robots-Tag: noindex
- Hướng sửa: Xác nhận chủ đích chặn index ở HTTP header.

### missing_security_headers - https://example.test/pricing

- Mức độ: low
- Bằng chứng: Thiếu header: HSTS, CSP, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy
- Hướng sửa: Cân nhắc thêm security headers (HSTS, CSP, X-Content-Type-Options...) ở tầng server/CDN.

### http_error - https://example.test/retired

- Mức độ: high
- Bằng chứng: HTTP 404
- Hướng sửa: Sửa URL hoặc khôi phục trang; cập nhật liên kết trỏ tới trang.

### missing_llms_txt - https://example.test/

- Mức độ: low
- Bằng chứng: /llms.txt trả HTTP 404
- Hướng sửa: llms.txt là gợi ý (không bắt buộc) giúp AI crawler hiểu site - cân nhắc thêm nếu định hướng GEO.
