# HỢP ĐỒNG BẰNG CHỨNG & KIỂM CHỨNG SỰ THẬT (EVIDENCE CONTRACT SSOT)

## 1. PHÂN TẦNG THÔNG TIN NGHIÊM NGẶT
Để chống bịa đặt (Anti-Hallucination), mọi nhận định trong hệ thống phải phân tách thành 3 tầng rõ ràng:

1. **Sự thật đo được (Fact):**
   - Là số liệu hoặc dữ kiện có thể truy vết chính xác về một file hoặc bảng cơ sở dữ liệu cụ thể (ví dụ: `fact_funnel_daily` ngày 2026-11-15 có 12,450 sessions).
   - Nếu không truy vết được nguồn ➔ Phải ghi rõ `[cần kiểm chứng]`, tuyệt đối không tự ý suy đoán con số.
2. **Suy luận logic (Inference):**
   - Là kết luận được rút ra từ phân tích sự thật (ví dụ: *"Doanh thu tăng 15% tương ứng với chiến dịch giảm giá ngày 11-11, suy luận rằng tính nhạy cảm về giá của người dùng là nguyên nhân chính"*).
   - Bắt buộc phải có cụm từ *"suy luận từ dữ kiện X"*.
3. **Đề xuất hành động (Recommendation):**
   - Là phương án giải quyết vấn đề dựa trên suy luận logic.
   - Phải nêu rõ giả định, chi phí đánh đổi và kỳ vọng đo lường.

---

## 2. NGUYÊN TẮC NHẤT QUÁN DỮ LIỆU
- Tổng các phần phải bằng tổng thể (ví dụ: tổng người dùng theo kênh phải khớp với tổng người dùng toàn hệ thống).
- Chênh lệch giữa các kỳ báo cáo phải được giải thích nguyên nhân.
- Khi hai nguồn dữ liệu có sự mâu thuẫn: phải lập tức báo cáo xung đột dữ liệu, cấm chọn lọc nguồn có lợi để bảo vệ luận điểm cá nhân.

---

## 3. EVIDENCE JSON SCHEMA (SSOT CHO VALIDATE_EVIDENCE.PY)

Mọi deliverable có số liệu (báo cáo, strategy, PRD, phân tích) phải đóng gói evidence JSON và chạy `./.venv/bin/python scripts/validate_evidence.py <file>` trước khi trình bày. Schema dưới đây là hợp đồng duy nhất - validator reject mọi claim thiếu field bắt buộc.

```json
{
  "as_of": "YYYY-MM-DD",
  "claims": [
    {
      "id": "c1",
      "claim": "Mô tả ngắn gọn claim đang chứng minh",
      "source": "duong-dan/tuong-doi-trong-repo.json hoặc https://...",
      "period": "YYYY-MM-DD/YYYY-MM-DD",
      "evidence_type": "fact | inference | recommendation",
      "confidence": "high | medium | low",
      "value": 123,
      "unit": "%",
      "metric": "ten_chi_so",
      "source_field": "a.b.c",
      "calculation": {"operator": "subtract", "inputs": ["c0", "c1"]}
    }
  ]
}
```

### Field bắt buộc (mọi claim)

| Field | Quy tắc |
|---|---|
| `id` | Định danh duy nhất trong file (`c1`, `c2`...). |
| `claim` | Mô tả claim ngắn gọn. |
| `source` | Đường dẫn tương đối trong repo (phải tồn tại) hoặc URL http(s). |
| `period` | Khoảng dữ liệu `YYYY-MM-DD/YYYY-MM-DD`. |
| `evidence_type` | `fact`, `inference` hoặc `recommendation` - khớp phân tầng mục 1. |
| `confidence` | `high`, `medium` hoặc `low`. |

### Field có điều kiện / tùy chọn

| Field | Khi nào bắt buộc |
|---|---|
| `value` | Bắt buộc khi `evidence_type=fact`. Với source `.json`, phải khớp đúng giá trị tại `source_field`. |
| `source_field` | Bắt buộc khi `source` là file `.json` và `evidence_type=fact` - đường dẫn field dạng `a.b.c` (hỗ trợ index list). |
| `metric` + `unit` | Tùy chọn; dùng để validator phát hiện conflict: 2 claims cùng `metric`+`period`+`unit` nhưng `value` khác nhau sẽ bị reject. |
| `calculation` | Tùy chọn; hiện chỉ hỗ trợ `{"operator": "subtract", "inputs": ["id_left", "id_right"]}` - kết quả phải bằng `value` của claim. |
| `as_of` | Ngày đóng gói evidence; `--max-age-days` có thể đánh dấu stale. |

### Validator kiểm tra gì

1. `as_of` đúng định dạng, không ở tương lai, không quá `--max-age-days`.
2. Mọi claim đủ field bắt buộc; `evidence_type`/`confidence` thuộc enum hợp lệ.
3. `source` tồn tại trong repo hoặc là URL; fact trỏ `.json` phải có `source_field` và `value` khớp thực tế.
4. Fact bắt buộc có `value`; calculation trừ phải khớp.
5. Phát hiện conflict cùng metric+kỳ có value khác nhau.

**Lưu ý dataset_mode:** evidence trích từ `analytics.sqlite` chỉ hợp lệ khi `dataset_mode='real'` (kiểm tra bằng `./.venv/bin/python scripts/query_analytics.py --check-dataset`). Evidence từ `dataset_mode='sample'` bị cấm dùng kết luận kinh doanh.

Xem ví dụ mẫu tại `scripts/validate_evidence.py` (docstring) hoặc tạo file tương tự rồi chạy validator.
