---
name: seo-technical-audit
description: Technical audit website/URL - crawlability, indexability, on-page HTML, render-blocking CSS/JS, redirects, schema, security headers, GEO readiness. Trigger khi user hỏi "audit site", "check technical SEO", "lỗi URL", "tại sao trang không index", "review HTML/CSS/JS của trang".
---

# SKILL: SEO TECHNICAL AUDIT (/seo-technical-audit)

## 1. MỤC TIÊU
Chẩn đoán lỗi kỹ thuật của website/URL bằng bằng chứng scan + code, không đoán.
Mọi phát hiện phải kèm URL, bằng chứng tái hiện được, và cách verify sau sửa.

---

## 2. NGUYÊN TẮC

- Scanner chỉ đọc HTML/HTTP công khai - KHÔNG render JS, KHÔNG đo CWV,
  KHÔNG đăng nhập. Phát hiện "không thấy lỗi" != "không có lỗi".
- Tách observation khỏi nguyên nhân: lỗi trên nhiều URL cùng template
  thường là lỗi template/CMS, không phải lỗi từng bài.
- Đối chiếu `packs/web-analytics/seo_geo_review.md` trước khi kết luận.
- Số liệu GSC/GA4 chỉ dùng khi `check_dataset` báo real - sample = cấm kết luận.

---

## 3. QUY TRÌNH

### Bước 1 - Chạy scan tự động
```bash
./.venv/bin/python scripts/scan_web.py --url <URL> --max-pages 30
# hoặc product-os scan --url <URL>
```
Output: `reports/web_scan.json` (machine) + `reports/web_scan.md` + `reports/web_web_review.md`.

### Bước 2 - Đọc findings theo nhóm
| Nhóm code | Ý nghĩa | Hành động |
|---|---|---|
| http_error, fetch_error, redirect_loop, redirect_chain | URL chết/chuyển hướng sai | Sửa URL, gộp redirect về 1 hop |
| robots_blocked, noindex, x_robots_noindex | Indexability | Xác nhận chủ đích; gỡ nếu sai |
| missing_title/h1/description/lang/charset/viewport | On-page cơ bản | Sửa template tương ứng |
| missing_canonical, duplicate_title, duplicate_meta_description | Trùng lặp | Kiểm tra intent từng trang trước khi đổi |
| thin_content, empty_anchor, missing_image_alt | Chất lượng trang | Review nội dung thật, không đoán bằng word count |
| render_blocking_script, heavy_inline_script/style, many_stylesheets | Hiệu năng tải | async/defer, tách file, gộp CSS |
| duplicate_id | HTML validity | ID phải duy nhất - ảnh hưởng anchor/label/JS |
| invalid_jsonld, missing_security_headers, missing_llms_txt, ai_bot_blocked | Schema/security/GEO | Review theo seo_geo_review.md mục 4 |
| orphan_page, deep_page | Internal link graph | Sửa điều hướng/nội bộ links |

### Bước 3 - Check sâu HTML/CSS/JS (scanner không làm được)
Khi cần audit kỹ hơn, mở source trang và kiểm tra thủ công:
- **CSS**: `display:none`/`visibility:hidden` trên nội dung chính, CSS ẩn text
  (cloaking), critical CSS thiếu, font blocking.
- **JS**: lỗi console (cần browser devtools), JS render nội dung chính
  (nếu content chỉ có sau JS -> scanner thấy trang rỗng), tracking conflicts.
- **HTML**: thẻ lồng sai, heading skip (H1->H3), table thiếu thẻ, form thiếu label.
- **CWV**: scanner không đo - dùng PageSpeed Insights/CrUX thủ công hoặc
  `product-os` mở rộng sau; ngưỡng LCP<2.5s, INP<200ms, CLS<0.1.

### Bước 4 - Đối chiếu dữ liệu (nếu có)
```bash
./.venv/bin/python scripts/query_analytics.py --funnel <feature_id>
# MCP: query_search, query_funnel_summary, check_dataset
```
Ưu tiên sửa trang có impressions/clicks GSC hoặc đóng góp funnel - không sửa
URL 0 traffic trước URL đang có demand.

### Bước 5 - Kết luận
Mỗi vấn đề: URL + bằng chứng + nguyên nhân (đã xác nhận/giả thuyết) +
phạm vi sửa (1 trang/template/toàn site) + cách verify. Tối đa 3 ưu tiên đầu.
Ghi quyết định vào decision log nếu có mục tiêu đo được.

## 4. OUTPUT
Báo cáo What -> So What -> Now What, bảng URL×lỗi×severity×owner(gợi ý).
