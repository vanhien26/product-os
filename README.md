# Universal Product OS

> Hệ điều hành Tri thức Sản phẩm, Tham mưu Chiến lược & Phản biện Tăng trưởng.

Universal Product OS là bộ khung tiêu chuẩn giúp các Product Lead, Tech Lead và Đội ngũ Phát triển xây dựng kho tri thức có cấu trúc, quản lý phễu chuyển đổi kinh doanh trên một file SQLite cục bộ và kích hoạt trợ lý AI Product Manager (Klaus) để phản biện độc lập.

---

## Khởi động nhanh trong 3 bước

### 1. Khởi tạo môi trường & Database phân tích
Chạy lệnh tự động để sinh cơ sở dữ liệu phân tích mẫu:
```bash
./setup.sh
```
Lệnh này sẽ tạo ra file `07_ANALYTICS/data/analytics.sqlite` nạp sẵn cấu trúc phễu và dữ liệu thử nghiệm.

### 2. Xem cấu hình dự án
Mở file `config.yaml` để điều chỉnh thông tin dự án, chỉ số mục tiêu (North Star) và các bước trong phễu chuyển đổi của bạn.

### 3. Tương tác cùng Trợ lý Klaus
Mở bất kỳ công cụ AI Agent nào (Antigravity, Cursor, Claude Code...) trong thư mục này và bắt đầu đặt câu hỏi. Klaus sẽ tự động tham chiếu dữ liệu và đưa ra phản biện kèm bộ ba Evidence đối chứng.

---

## Cấu trúc thư mục chính

* `00_HARNESS_CORE/`: Hiến pháp tư duy, hợp đồng bằng chứng và nguyên tắc tăng trưởng.
* `01_STRATEGIC_PLAN/`: Kế hoạch mục tiêu năm (OKRs) và lộ trình phát triển.
* `02_FRAMEWORKS/`: Khung tư duy sản phẩm (First Principles, JTBD, 4 Zones, Critical Thinking).
* `06_PRD_SPECS/`: Mẫu tài liệu đặc tả tính năng 7 phần chuẩn mực.
* `07_ANALYTICS/`: Trạm dữ liệu phân tích SQLite và script truy vấn.
* `08_DECISION_LOG/`: Sổ cái quyết định và sổ cái ươm mầm sáng kiến.
* `scripts/`: Bộ công cụ dòng lệnh phân tích số liệu, tính điểm RICE, đánh giá A/B test.
* `.agents/`: Quy tắc và kỹ năng của AI Product Manager Klaus.
