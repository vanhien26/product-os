# REPORTING GUIDELINES (GENERIC SSOT)

> Chuẩn trình bày báo cáo/slide/phân tích áp dụng cho mọi dự án instantiate từ template này.
> Domain pack có thể bổ sung glossary và quy chuẩn riêng trong `packs/<domain>/glossary.md`.

## 1. CẤU TRÚC BÁO CÁO 3 TẦNG (BẮT BUỘC)

Mọi báo cáo phân tích phải theo format What -> So What -> Now What:

1. **Action Title:** 1 câu kết luận gồm [chủ đề] + [hiện trạng/xu hướng] + [nguyên nhân cốt lõi].
2. **What:** số liệu sạch kèm điểm so sánh (target, baseline, kỳ trước) + nguồn dữ liệu.
3. **So What:** tác động kinh doanh, điểm nghẽn, rủi ro.
4. **Now What:** hành động cụ thể theo thứ tự logic, kèm owner và deadline.

## 2. CẤM KỴ

- Không số liệu trần trụi không có điểm quy chiếu.
- Không dùng ký tự En Dash hoặc Em Dash; chỉ dùng hyphen (-), hai chấm, hoặc tách câu.
- Không nhãn ưu tiên viết tắt (kiểu P-kèm-số); trình bày theo thứ tự logic.
- Không từ ngữ sáo rỗng/văn mẫu AI (guard bởi `scripts/guard_vocabulary.py`).
- Không đưa số liệu không truy được về nguồn; ghi `[cần verify]` thay vì bịa.
- Không dùng dữ liệu `dataset_mode=sample` để kết luận.

## 3. PHÂN LOẠI NGUỒN LƯU LƯỢNG (nếu dự án có khái niệm paid/organic)

Khai báo trong domain pack glossary. Nguyên tắc chung:
- Tách rõ nguồn tự nhiên/organic vs trả phí.
- Không trộn paid xen kẽ ngang hàng với organic trong bảng số liệu.

## 4. TAG BẰNG CHỨNG (chỉ dùng trong báo cáo chính thức)

- `[D]` Decision - thảo luận/quyết định chiến lược.
- `[R]` Result - số liệu/kết quả đo được.
- `[F]` Reference - tài liệu tham khảo.

Không dùng các tag này trong trao đổi thông thường.

## 5. DELIVERABLE CÓ SỐ LIỆU

Phải đóng gói evidence JSON theo `00_HARNESS_CORE/EVIDENCE_CONTRACT.md` và chạy:

```bash
./.venv/bin/python scripts/validate_evidence.py evidence.json
```

trước khi trình bày.
