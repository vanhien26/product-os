# FUNNEL - WEB CHUẨN (map vào fact_funnel_daily 4 bước)

Kernel schema cố định 4 bước. Với dự án web, map funnel kinh doanh vào 4 bước như sau -
điều chỉnh tên bước trong `config.yaml > funnel_stages` cho đúng ngữ cảnh dự án.

## Bảng map chuẩn

| Bước schema | Tên gợi ý (web) | Metric cột | Nguồn GA4 |
|---|---|---|---|
| `step_1_visits` | Lượt truy cập trang | `sessions` hoặc `screenPageViews` | GA4 sessions / page_views |
| `step_2_engagements` | Tương tác có ý nghĩa | `engaged_sessions` hoặc event tương tác chính | GA4 engagedSessions / key event trung gian |
| `step_3_conversions` | Hoàn tất hành động chính | `key_events` (signup, purchase, lead...) | GA4 keyEvents |
| `step_4_value_events` | Phát sinh giá trị | `purchase` / revenue events | GA4 purchases + `purchaseRevenue` |

## Quy tắc map

1. **step_1 là mẫu số của mọi CVR** - phải là đại lượng cùng đơn vị xuyên suốt (không trộn sessions với users).
2. Mỗi bước phải là tập con của bước trước (funnel thực sự lồng nhau), nếu không CVR >100% sẽ phá vỡ ý nghĩa.
3. `revenue_vnd` chỉ điền khi có doanh thu thật; đổi tên cột/đơn vị trong schema nếu dự án dùng currency khác.
4. Event trung gian (step_2) chọn event có ý nghĩa kinh doanh, không chọn pageview thường.
5. **Scope theo feature:** map có nhiều feature thì mọi metric step phải có filter (`pagePath`, `eventName`...).
   Không scope metric toàn property cho từng feature.
6. **Scope revenue:** revenue phải gắn với event hoặc filter riêng của feature. Không gán purchaseRevenue
   toàn property cho nhiều feature.
7. **Không trộn đơn vị đo:** sessions là session-level, eventCount là event-level. Trộn hai loại trong cùng
   phễu sẽ làm CVR vượt 100%; adapter in cảnh báo, người đọc phải kiểm tra lại map.

## Ví dụ: site content + conversion

```text
sessions (landing) -> engaged_sessions -> sign_up key event -> purchase
```

## Ví dụ: web tool / utility (PLG-style)

```text
page_views (tool) -> tool_interaction event -> signup key event -> activation/paid
```

## Khi funnel >4 bước

Schema kernel chỉ có 4 bước. Nếu funnel thật có nhiều hơn (ví dụ: visit -> engage -> signup -> KYC -> cashin -> MAU),
chọn 4 bước có ý nghĩa kinh doanh nhất cho `fact_funnel_daily`, và lưu funnel đầy đủ trong pack
(funnel.md của domain pack) dưới dạng tài liệu - hoặc mở rộng schema trong instance của bạn.
