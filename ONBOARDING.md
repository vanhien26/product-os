# ONBOARDING - CHECKLIST INSTANTIATE DỰ ÁN MỚI

Quy trình chuẩn để biến template này thành Product OS của một dự án cụ thể.
Agent khi nhận yêu cầu "setup dự án mới" phải đi theo checklist này và HỎI người dùng
đủ thông tin - tuyệt đối không tự bịa giá trị.

---

## BƯỚC 0 - INTENT

Xác nhận với người dùng: đây là dự án web dùng GA4/GSC/GTM hay domain khác?
- Web -> dùng pack baseline `packs/web-analytics`.
- Khác -> tạo pack riêng từ `_template_pack/` trước.

## BƯỚC 1 - CHẠY INTAKE SCRIPT (khuyến nghị)

```bash
./.venv/bin/python scripts/init_project.py
```

Script hỏi lần lượt 5 nhóm thông tin và điền `config.yaml` (giữ nguyên comments):

| Nhóm | Thông tin cần hỏi người dùng |
|---|---|
| 1. Project Information | Tên dự án, domain nghiệp vụ, mô tả, owner |
| 2. North Star & Funnel | Tên chỉ số mục tiêu, target, baseline, tên 4 bước funnel |
| 3. Google Services | GA4 Property ID, GSC site URL, GTM Container ID, **đường dẫn** service account JSON (không phải nội dung) |
| 4. Domain Pack | Xác nhận web hay custom pack |
| 5. Ghi config | Tự động - backup config cũ, validate YAML |

**Nếu chạy non-interactive:** `./.venv/bin/python scripts/init_project.py --yes`
(dùng default - chỉ phù hợp smoke test, không dùng cho dự án thật).

## BƯỚC 2 - CREDENTIALS (NGƯỜI DÙNG TỰ LÀM)

Agent chỉ cần biết **đường dẫn file** - tuyệt đối không yêu cầu dán nội dung JSON,
không đọc file credentials, không commit vào repo.

Người dùng cần chuẩn bị:
1. Service account JSON trên Google Cloud, add vào:
   - GA4 property với vai trò **Viewer**
   - GSC property với vai trò **Full** hoặc **Restricted**
2. Đặt file JSON NGOÀI repo (ví dụ `~/.config/product-os/credentials/`).
3. Export env vars trong shell trước khi ingest:

```bash
export GA4_PROPERTY_ID=<so_property>
export GA4_CREDENTIALS_PATH=/path/to/sa-ga4.json
export GSC_SITE_URL=sc-domain:example.com   # hoặc https://example.com/
export GSC_CREDENTIALS_PATH=/path/to/sa-gsc.json
export GTM_CONTAINER_ID=GTM-XXXXXX           # tham chiếu, không bắt buộc cho ingest
```

## BƯỚC 3 - EVENT MAP (GA4)

```bash
# init_project.py đã copy sẵn mẫu; giờ điền event thật:
# packs/web-analytics/ga4_event_map.yaml
```

Với mỗi feature/funnel cần map:
- `visits` -> metric chuẩn (`sessions`, `screenPageViews`...)
- `engagements` -> metric hoặc event tương tác chính
- `conversions` -> key event chính (sign_up, lead_submit...)
- `value_events` -> event giá trị (purchase, subscription...)

Event names lấy từ GTM container (SSOT định nghĩa event) - xem `packs/web-analytics/funnel.md`.

## BƯỚC 4 - CHIẾN LƯỢC & TRI THỨC

1. Copy `01_STRATEGIC_PLAN/STRATEGY_TEMPLATE.md` -> `STRATEGY_<NAM>.md`, điền OKR thật.
2. Điền `08_DECISION_LOG/incubator_backlog.md` các ý tưởng đầu tiên.
3. Đăng ký nguồn tri thức vào `00_HARNESS_CORE/knowledge_registry.yaml`.
4. (Tùy chọn) Tạo domain pack riêng nếu domain đủ lớn.

## BƯỚC 5 - VERIFY

```bash
./scripts/verify.sh
./.venv/bin/python scripts/query_analytics.py --check-dataset   # kỳ vọng: empty
./.venv/bin/python packs/web-analytics/ingest_ga4_api.py --days 7   # thử ingest
./.venv/bin/python packs/web-analytics/ingest_gsc_api.py --days 30
./scripts/verify.sh                                             # verify lại
```

## BƯỚC 6 - ĐỊNH KỲ

- Ingest định kỳ (khuyến nghị hàng ngày cho GA4, hàng tuần cho GSC).
- `./scripts/verify.sh` sau mọi thay đổi scripts/schema.
- `scripts/track_decisions.py --audit` hàng tuần đối soát quyết định đến hạn.
