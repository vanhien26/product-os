# Quy trình rà soát SEO và GEO sau khi scan website

**Cập nhật:** 2026-11-28

Tài liệu dùng cho mọi dự án web đã onboarding. Kết quả `reports/web_scan.json` là bằng chứng từ HTML và HTTP công khai. GA4, GSC, CMS và codebase chỉ được dùng khi dự án đã kết nối nguồn tương ứng. Không suy ra thứ hạng, AI citations hay hiệu quả kinh doanh từ HTML đơn lẻ.

## 1. Phân biệt phát hiện và kết luận

| Câu hỏi | Bằng chứng cần có | Kết luận được phép |
|---|---|---|
| Trang có thể truy cập? | HTTP status, robots.txt, liên kết nội bộ, sitemap | Nêu URL lỗi hoặc bị chặn, không khẳng định Google đã index |
| Trang có tín hiệu SEO cơ bản? | Title, description, H1, canonical, noindex, ngôn ngữ, alt | Nêu lỗi cụ thể; canonical vắng mặt là mục cần review, không mặc định là lỗi |
| Dữ liệu có cấu trúc đúng? | JSON-LD parse được, loại schema phù hợp, giá trị khớp nội dung hiển thị | JSON hợp lệ chỉ là bước đầu; cần kiểm tra schema theo loại trang |
| Nội dung có giúp người đọc? | Câu hỏi/ý định tìm kiếm, thông tin trực tiếp, nguồn và tác giả phù hợp | Cần review thủ công; không chấm bằng mật độ từ khóa hoặc độ dài máy móc |
| Trang có giá trị kinh doanh? | GSC query/page, GA4 landing page và event chuyển đổi cùng kỳ | So sánh trang với baseline/target trước khi ưu tiên sửa |
| Trang xuất hiện trong câu trả lời AI? | Dữ liệu trích dẫn hoặc referral có nguồn và kỳ rõ ràng | Không suy ra từ schema, `llms.txt` hoặc điểm SEO nội bộ |

Với AI citation, tra `ai_citations.md`: Bing AI Performance và Clarity AI Visibility là nguồn citation theo phạm vi riêng; Clarity AIPlatform là lượt truy cập sau click. Giữ riêng các phép đo và kỳ dữ liệu.

## 2. Thứ tự review

1. **Truy cập và indexability:** Sửa URL trả lỗi, liên kết hỏng, chặn robots ngoài ý muốn và `noindex` sai mục đích. `robots.txt` không thay thế `noindex`.
2. **Nội dung và intent:** Với từng nhóm trang quan trọng, xác định người dùng đang tìm câu trả lời hay muốn hoàn tất tác vụ. Đối chiếu H1, phần trả lời chính và bước tiếp theo trên trang. Không sao chép một công thức nội dung cho mọi trang.
3. **Thông tin có thể kiểm chứng:** Với nội dung ảnh hưởng sức khỏe, tài chính hoặc an toàn, kiểm tra nguồn gốc, ngày cập nhật, người chịu trách nhiệm và độ chính xác của tuyên bố. Không tự tạo tác giả, đánh giá hoặc số liệu.
4. **Dữ liệu có cấu trúc:** Kiểm tra JSON-LD và loại schema phù hợp với nội dung thực tế. Không thêm schema chỉ để kỳ vọng rich result hay AI citation.
5. **Đo lường:** Ghép URL scan với GSC query/page và GA4 landing page/event khi có dữ liệu. Ưu tiên lỗi trên trang có nhu cầu tìm kiếm hoặc đóng góp chuyển đổi; nếu chưa có dữ liệu, ghi rõ đây là ưu tiên kỹ thuật tạm thời.
6. **Kiểm tra lại:** Scan URL sau khi sửa, đối chiếu GSC/GA4 ở kỳ phù hợp và ghi quyết định vào decision log nếu thay đổi có mục tiêu kinh doanh.

## 3. Cách đề xuất sửa

Mỗi đề xuất phải ghi: URL, phát hiện có bằng chứng, nguyên nhân đã xác nhận hay còn là giả thuyết, ảnh hưởng tới người dùng, phạm vi sửa, người phụ trách theo vai trò và cách kiểm tra lại. Không gán điểm GEO/SEO tuyệt đối hoặc cam kết tăng traffic khi thiếu dữ liệu kiểm chứng.

## 4. Các nhánh review sau onboarding

Sau `product-os scan`, đọc `reports/web_review.md` trước khi lập kế hoạch. Báo cáo máy chỉ chọn trang và vấn đề cần kiểm tra; người phụ trách phải mở trang và đối chiếu nguồn dữ liệu để chốt giải pháp.

| Nhánh | Đầu vào tối thiểu | Việc cần kiểm tra | Đầu ra |
|---|---|---|---|
| Technical audit | Scan HTML/HTTP, sitemap, robots, codebase nếu có; `reports/cwv.md` nếu đã chạy `check_cwv.py`; `fact_index_daily` nếu đã chạy `ingest gsc-inspect` | URL lỗi, chuyển hướng, indexability, canonical, title trùng, JSON-LD sai, độ phủ scan, trang có trong sitemap nhưng chưa thấy inbound link, verdict index coverage, CWV lab vs field | Danh sách URL, lỗi tái hiện được, nguồn gây lỗi và cách verify sau sửa |
| Revamp web | Nhóm URL, hành trình người dùng, baseline theo trang, mục tiêu sản phẩm | Trang nào cần giữ, gộp, chuyển hướng hoặc thay đổi cấu trúc; xem tác động tới URL, internal links, tracking và CTA | Bản đồ URL cũ/mới, thay đổi theo template, kế hoạch kiểm tra tracking và indexability |
| Tối ưu content | Query GSC, trang hiện có, nội dung hiển thị, đối thủ trực tiếp khi cần | Người tìm muốn câu trả lời hay thao tác gì; phần nào thiếu thông tin có thể kiểm chứng; title và nội dung có cùng intent không | Brief sửa từng trang: câu hỏi cần trả lời, bằng chứng, phần cần thêm/bỏ, liên kết phù hợp |
| Topical authority | Query theo cụm ý định, URL và internal links, trang có hiệu suất | Có nhiều trang giải cùng câu hỏi không; chủ đề nào thiếu trang hữu ích; trang trụ cột nào giúp người đọc đi tiếp | Bản đồ chủ đề và URL có lý do rõ ràng; không tạo thêm trang chỉ để tăng số lượng |
| E-E-A-T | Nội dung, nguồn, tác giả, ngày cập nhật, quy trình biên tập | Claim quan trọng có nguồn hỗ trợ không; ai chịu trách nhiệm; nội dung nhạy cảm đã được chuyên gia kiểm tra chưa | Danh sách claim cần sửa hoặc xác minh và người kiểm duyệt |
| Web tactics | Trang đích, kênh vào, trạng thái thiết bị, hành động tiếp theo | Navigation, liên kết nội bộ, mẫu biểu, hiển thị mobile, tải trang (`cwv.md`), điểm thoát | Thử nghiệm cụ thể trên trang và chỉ số đo trước/sau |
| CRO | GA4 event và landing page, funnel, mục tiêu kinh doanh | CTA có dẫn đúng bước tiếp theo không; event có đo được thao tác và hoàn tất không; rớt ở bước nào | Giả thuyết chuyển đổi, thay đổi nhỏ, guardrail và cách đối soát |

**Quy tắc chọn việc:** Đưa ra tối đa ba thay đổi đầu tiên. Mỗi thay đổi phải nêu URL hoặc nhóm trang, bằng chứng hiện trạng, điểm so sánh, tác động có thể kiểm chứng, chi phí sửa và bất định chính. GSC không có dòng cho URL chỉ là thiếu dữ liệu quan sát; không được kết luận trang không có nhu cầu. Một lần chụp SERP không phải xu hướng. Nếu thiếu dữ liệu, ưu tiên xác minh nguồn trước khi đề xuất revamp lớn.

**GEO - bằng chứng mới (2025, chi tiết `00_HARNESS_CORE/SEO_GEO_RESEARCH_SSOT.md`):**
- AI Search (ChatGPT, Perplexity, AI Overviews) thiên lệch mạnh về **earned media** - nguồn third-party uy tín - hơn brand-owned content (paper arXiv 2509.08919). Khi review topical authority hoặc đề xuất GEO, ưu tiên cả hướng off-page/review/so sánh bên thứ ba, không chỉ content trên Website.
- AI Overviews giảm CTR nhóm informational ~34.5% (Ahrefs 300k keywords) nhưng zero-click rate không tăng theo thời gian (Semrush 200k keywords) - đánh giá tác động theo intent, không kết luận "SEO chết".
- `llms.txt` adoption ~2.1% và chưa có tương quan với AI citation (Web Almanac 2025, SE Ranking 300k domains) - giữ severity thấp, không ưu tiên.
- robots.txt chặn AI **search bot** (OAI-SearchBot, Claude-SearchBot, PerplexityBot) = mất AI answer visibility; chặn **training bot** (GPTBot, ClaudeBot, Google-Extended) chỉ ảnh hưởng model training - scan_web.py đã phân nhóm và gán severity khác nhau.

**Giới hạn tự động hóa:** Scanner không render JavaScript, không đăng nhập, không xác thực tác giả, không đánh giá claim, không đo AI citation. CWV đo được qua `check_cwv.py` (PSI API) khi có `PSI_API_KEY`; index coverage đo được qua `ingest gsc-inspect` (quota ~2000 URL/ngày). Hành vi đăng nhập và claim vẫn cần review thủ công. Schema hợp lệ, `llms.txt` và CWV tốt đều không phải bằng chứng trang sẽ xuất hiện trong AI Overviews.

## Nguồn tham khảo và phạm vi kế thừa

- Từ MoMo Base: `02_FRAMEWORKS/seo-execution-sop.md` gợi ý quy trình intent -> kiến trúc thông tin -> QA -> đo chuyển đổi. `04_MOSPARK_PLATFORM/mospark_seo_geo_score.md` gợi ý kiểm tra trước xuất bản. `02_FRAMEWORKS/ai_signal_driven_seo_workflow.md` gợi ý dùng tín hiệu GSC để chọn trang cần làm mới. Đây là kinh nghiệm của một dự án, không phải chuẩn điểm hoặc ngưỡng áp dụng chung.
- [Google Search Central: AI features](https://developers.google.com/search/docs/appearance/ai-features) nêu các nguyên tắc SEO nền tảng vẫn áp dụng; không yêu cầu file AI hoặc schema đặc biệt để vào AI Overviews.
- [Google Search Central: nội dung hữu ích](https://developers.google.com/search/docs/fundamentals/creating-helpful-content) nhấn mạnh nội dung phục vụ người đọc, độ chính xác và thông tin tác giả phù hợp.
- [Google Search Central: structured data](https://developers.google.com/search/docs/appearance/structured-data/sd-policies) không bảo đảm rich result dù markup đúng.
- [Claude SEO](https://github.com/AgriciDaniel/claude-seo) gợi ý tách technical, content, schema, GEO, search experience và theo dõi thay đổi thành các workflow riêng. Product OS chỉ kế thừa cách phân việc, không nhập điểm số hoặc các giả định xếp hạng của repo này.
- [OpenSEO site audits](https://openseo.so/docs/site-audits) gợi ý hiển thị rõ số trang đã quét, trang bị chặn và giới hạn mẫu. [OpenSEO audit skill](https://github.com/every-app/open-seo/blob/main/plugins/openseo/skills/seo-audit/SKILL.md) gợi ý nghiên cứu rộng nhưng chỉ đề xuất ít việc có bằng chứng, đồng thời tách quan sát khỏi nguyên nhân.
- `00_HARNESS_CORE/SEO_GEO_RESEARCH_SSOT.md` - SSOT nội bộ: timeline Google updates 2025, số liệu AI Overviews/AIO CTR, GEO papers, AI crawler taxonomy, llms.txt evidence. Review hàng quý.
