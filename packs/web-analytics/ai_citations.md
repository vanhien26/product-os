# AI citation từ Bing Webmaster Tools và Microsoft Clarity

**Cập nhật:** 2026-11-28

## Vai trò của từng nguồn

| Nguồn | Quan sát được | Điều kiện | Không được suy ra |
|---|---|---|---|
| Bing Webmaster Tools AI Performance | Cited pages, grounding queries và xu hướng citation trong Copilot, Bing AI summaries và một số đối tác | Site được xác minh; xuất CSV/Excel từ AI Performance | Toàn bộ AI citation trên Internet, lượt click, ranking hoặc tác động nhân quả của một lần sửa |
| Clarity AI Visibility | Citation, cited pages, query/topic và xu hướng cho domain đã xác minh | Clarity project và verified AI Visibility domain; MCP đăng nhập OAuth | Cùng phạm vi với Bing hoặc số click từ citation |
| Clarity AIPlatform | Phiên truy cập từ link trên các AI platform độc lập, hành vi và chuyển đổi sau click | Clarity đã cài, tracking và consent phù hợp | Số citation, tất cả lượt truy cập từ AI search hoặc Google AI Overviews |

**Kết luận vận hành:** Khi dự án đặt mục tiêu GEO, hỏi tình trạng Bing Webmaster Tools và Clarity trong onboarding. Không bắt buộc hai nguồn để hoàn tất onboarding hoặc scan kỹ thuật. Báo cáo thiếu nguồn phải ghi "chưa kết nối" thay vì số không. Không cộng Bing và Clarity thành một tổng citation vì phạm vi có thể giao nhau.

## Lấy dữ liệu

1. Trong Bing Webmaster Tools, xác minh site và mở AI Performance. Xuất page-level citations và grounding queries với kỳ dữ liệu rõ ràng. Bản export có thể là CSV hoặc Excel. Hiện Product OS chưa có API chính thức được xác nhận cho AI Performance nên dùng export thủ công.
2. Trong Clarity, xác minh AI Visibility domain và kết nối [Clarity MCP](https://learn.microsoft.com/en-us/clarity/third-party-integrations/clarity-mcp-server) bằng OAuth. Đọc citations, cited pages, queries và trends. Không lưu token hay session recording vào repo.
3. Để đưa số liệu vào Product OS, chuẩn hóa export hoặc kết quả MCP thành CSV dưới đây. Việc chuẩn hóa cần đối chiếu tên cột và kỳ dữ liệu của file gốc; không tự gán citation cho URL hoặc ngày không có trong nguồn.

```csv
source,period_start,period_end,report_view,page,grounding_query,citations
bing_ai_performance,2026-11-01,2026-11-07,page,https://example.com/guide,,12
bing_ai_performance,2026-11-01,2026-11-07,query,,how to choose a plan,8
clarity_ai_visibility,2026-11-01,2026-11-07,page,https://example.com/guide,,10
```

Đây là **ví dụ cấu trúc**, không phải dữ liệu thật. Chạy:

```bash
product-os ingest ai-citations-csv /path/to/normalized-citations.csv
product-os review-web
```

`report_view=page` cần URL và query trống; `report_view=query` cần grounding query và URL trống. Hai view không được cộng vì một citation có thể xuất hiện ở cả hai. Data mart lưu source và kỳ đo; review chỉ hiển thị page view của kỳ kết thúc mới nhất theo từng nguồn. File gốc cần lưu ngoài repo hoặc trong nơi được dự án cho phép.

## Ranh giới diễn giải

- Citation là lần nội dung được hiển thị làm nguồn trong câu trả lời AI. AI referral là phiên truy cập sau khi người dùng nhấp link. Conversion là hành động tiếp theo trên website hoặc app. Báo cáo ba chỉ số riêng.
- Bing AI Performance là dữ liệu tổng hợp và có lấy mẫu. Các view có thể không khớp tổng; grounding query không phải nguyên văn câu hỏi của người dùng.
- Clarity MCP cung cấp AI Visibility citations khi domain đã xác minh. AIPlatform channel trong Clarity dựa vào referrer và chỉ bao phủ những nền tảng được hỗ trợ; referrer ẩn có thể rơi vào Direct.
- Không dùng một kỳ citation để kết luận việc sửa nội dung đã gây ra thay đổi. Đối chiếu baseline, mùa vụ, thay đổi nhu cầu và dữ liệu GSC/GA4.

## Nguồn chính thức

- [Bing Webmaster Tools: AI Performance](https://www.bing.com/webmasters/help/ai-performance-9f8e7d6c)
- [Microsoft Clarity MCP Server](https://learn.microsoft.com/en-us/clarity/third-party-integrations/clarity-mcp-server)
- [Microsoft Clarity: AIPlatform channel](https://learn.microsoft.com/en-us/clarity/insights/ai-channel-group)
