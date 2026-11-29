# Meta Ads Pack (Insights + Safe Execution Guardrails)

Pack này kết nối **Meta Marketing API** (hoặc file CSV export từ Ads Manager) vào bảng `fact_ads_daily` trong Data Mart của Product OS, phục vụ đối soát chi phí quảng cáo với doanh thu thực tế (`fact_commerce_daily` / `fact_funnel_daily`).

## Nguyên tắc an toàn bắt buộc

1. **System User Token (không dùng User Token cá nhân):** Tạo System User trong Meta Business Manager, chỉ gán đúng Ad Account (`act_...`) cần theo dõi. Lưu token vào biến môi trường `META_ACCESS_TOKEN` (ngoài repo).
2. **Tách quyền Đọc (`ads_read`) và Ghi (`ads_management`):**
   - Chế độ mặc định khuyến nghị: `access_mode: read_only` (chỉ đọc Insights để tính True Blended ROAS và phát hiện campaign vượt CPA).
   - Nếu dùng Meta Ads MCP có quyền `ads_management`: mọi campaign/ad set/ad tạo mới bắt buộc ở trạng thái `PAUSED`, đặt trần Account Spending Limit ở Meta Billing, và mọi lệnh chỉnh ngân sách phải ghi vào `decision_audit_trail` (`log_decision`) kèm `review_date` sau 7 ngày để bảo vệ Learning Phase.
3. **Không tin ROAS tự báo cáo của Pixel:** Luôn đối soát `ads_reported_revenue` với `backend_revenue` qua view `v_ads_blended_roas` hoặc tool MCP `query_ads`.
4. **Chốt chặn bắt buộc trước khi ghi:** Luôn gọi MCP tool `check_ads_action_guard` trước bất kỳ lệnh `create_*`, `update_budget`, `update_targeting` nào. Xem đầy đủ checklist thông tin khách hàng cần cung cấp và vai trò của agent tại [00_HARNESS_CORE/OPERATING_LOOP.md](../../00_HARNESS_CORE/OPERATING_LOOP.md#quy-tr%C3%ACnh-set-meta-ads-t%E1%BB%B1-%C4%91%E1%BB%99ng-qua-agent-human-in-the-loop).

## Cách sử dụng

- **Nạp từ Meta Marketing API (read-only Insights):**
  ```bash
  export META_ACCESS_TOKEN=...
  export META_AD_ACCOUNT_ID=act_123456789
  product-os ingest meta-ads --days 30
  ```
- **Nạp từ CSV export Ads Manager:**
  ```bash
  product-os ingest meta-ads-csv /path/to/meta-ads-export.csv
  ```
- **Kết nối Meta Ads MCP (tuỳ chọn cho Claude/Cursor/Antigravity):**
  - Official Remote MCP: `https://mcp.facebook.com/ads` (OAuth trực tiếp).
  - Self-hosted: dùng System User Token qua env `META_ACCESS_TOKEN`.
