# GLOSSARY - WEB ANALYTICS PACK

Từ điển thuật ngữ chuẩn cho mọi dự án web dùng GA4 + GSC + GTM.
Domain pack khác kế thừa pack này và bổ sung thuật ngữ riêng.

## 1. THUẬT NGỮ CHUẨN (dùng thống nhất)

| Dùng | Không dùng | Lý do |
|---|---|---|
| "phiên (session)" | "lượt truy cập" khi nói GA4 | GA4 định nghĩa session rõ; "truy cập" mơ hồ giữa visit/pageview |
| "người dùng hoạt động" | "user" trần | Phải gắn định nghĩa active (engaged session / key event) |
| "kênh tự nhiên (organic)" | "free traffic" | "Free" gây nhầm với direct/referral |
| "key event" | "conversion goal" (GA4 cũ gọi conversion) | Thuật ngữ GA4 mới: key event |
| "engaged session" | "session chất lượng" | GA4 định nghĩa: >10s hoặc key event hoặc 2+ pageviews |

## 2. CHỈ SỐ & ĐỊNH NGHĨA

| Chỉ số | Định nghĩa | Nguồn chuẩn |
|---|---|---|
| Sessions | Phiên có tương tác trong khoảng thời gian | GA4 `sessions` |
| Active Users | Người dùng có engaged session hoặc key event | GA4 `activeUsers`/`engagedSessions` |
| Engagement Rate | Engaged sessions / Sessions | GA4 `engagementRate` |
| Key Event Rate | Sessions có key event / Sessions | GA4 `keyEvents` |
| Organic Search Clicks | Click từ kết quả tự nhiên | GSC `clicks` (query/page level) |
| Impressions | Lần hiển thị URL trong SERP | GSC `impressions` |
| Average Position | Thứ hạng trung bình weighted theo impressions | GSC `position` |
| CTR (search) | Clicks / Impressions | GSC `ctr` - luôn kèm position để diễn giải |

## 3. PHÂN LOẠI NGUỒN TRAFFIC (bắt buộc tách khi báo cáo)

- **Tự nhiên (Non-paid):** Organic Search, Direct, Referral, AI/Assistant referrals.
- **Trả phí (Paid):** Paid Search, Paid Social, Display.
- **Nguyên tắc:** mọi bảng traffic phải tách 2 nhóm kèm tỷ trọng %. Không trộn paid xen kẽ ngang hàng organic.

## 4. EVENT NAMING (GTM -> GA4 -> Data Mart)

- Tên event snake_case, dạng `<đối_tượng>_<hành_động>` (ví dụ: `calculator_used`, `signup_completed`).
- Mọi key event phải có định nghĩa rõ trigger trong GTM container trước khi map vào funnel.
- Không đổi tên event đã thu thập - tạo event mới và deprecate event cũ.

## 5. TỪ CẤM / KHẨU NGỮ

- Không dùng "sàn", "toàn sàn" -> dùng "toàn website", "nền tảng web".
- Không gọi API GA4/GSC nếu policy tổ chức cấm - dùng CSV export.
- Không trích chỉ số GSC (position, CTR) như chỉ số traffic tuyệt đối.
