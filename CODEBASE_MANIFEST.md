# CODEBASE MANIFEST & PRODUCT OS OPERATING BLUEPRINT
> Hệ điều hành Tri thức Sản phẩm & Bộ não Tham mưu Tăng trưởng (Product Knowledge OS)  
> Mục tiêu: Điểm xuất phát bắt buộc cho mọi thành viên đội ngũ và AI Agent

---

## 1. ĐỊNH DANH & BẢN CHẤT CỦA HỆ THỐNG
Đây không phải là một kho tài liệu tĩnh thông thường. Đây là **Hệ điều hành Sản phẩm (Product OS)** kết hợp giữa:
1. **Kho Tri thức có cấu trúc (Knowledge as Code):** Toàn bộ chiến lược, quy tắc tư duy, nghiên cứu sản phẩm và quyết định được lưu trữ dưới dạng Markdown sạch.
2. **Trạm Dữ liệu phân tích cục bộ (Local Analytical Data Mart):** Một cơ sở dữ liệu SQLite gọn nhẹ (`07_ANALYTICS/data/analytics.sqlite`) lưu trữ số liệu phễu chuyển đổi thực tế.
3. **Bộ não Phản biện AI (AI Product Manager - Klaus):** Trợ lý phản biện độc lập bám số liệu, đánh giá tính khả thi và luôn đi kèm bộ ba bằng chứng kiểm chứng (Case Study, Paper khoa học, Ý tưởng ươm mầm).

---

## 2. BẢN ĐỒ KIẾN TRÚC THƯ MỤC (TOPOLOGY)

```text
product_os/
├── CODEBASE_MANIFEST.md      # [SSOT] Bản đồ toàn cảnh hệ thống
├── AGENTS.md                 # Quy chuẩn vận hành bắt buộc cho AI Agent
├── README.md                 # Hướng dẫn khởi động nhanh
├── config.yaml               # Bảng cấu hình dự án trung tâm
├── 00_HARNESS_CORE/          # Hiến pháp tư duy (What-So What-Now What) và hợp đồng bằng chứng
├── 01_STRATEGIC_PLAN/        # Kế hoạch chiến lược năm, OKRs và bản đồ mục tiêu
├── 02_FRAMEWORKS/            # Bộ khung tư duy: First Principles, JTBD, 4 Zones, Critical Thinking
├── 05_DOMAINS/               # Phân nhóm các mảng sản phẩm / danh mục nghiệp vụ
├── 06_PRD_SPECS/             # Hồ sơ đặc tả tính năng sản phẩm chuẩn 7 phần (PRD Specs)
├── 07_ANALYTICS/             # Trạm dữ liệu SQLite phân tích phễu chuyển đổi và từ khóa
│   └── data/analytics.sqlite # Cơ sở dữ liệu phân tích tập trung
├── 08_DECISION_LOG/          # Sổ cái quyết định và Sổ cái ươm mầm thử nghiệm (Incubator Backlog)
├── scripts/                  # Bộ công cụ dòng lệnh (CLI): phân tích, đo lường A/B, tính điểm RICE
└── .agents/                  # Cấu hình Trợ lý Klaus (Rules và Skills phản biện chuyên sâu)
```

---

## 3. CƠ CHẾ VẬN HÀNH 3 NẤC CỐT LÕI

1. **Tư duy Không số liệu trần trụi (No Naked Numbers):**
   Mọi con số đưa ra thảo luận đều phải có điểm so sánh (so với mục tiêu, so với tuần trước, hoặc so với mức chuẩn cơ sở).
2. **Cấu trúc tư duy 3 tầng bắt buộc:**
   * **What:** Hiện tượng thực tế, số liệu sạch là gì?
   * **So What:** Tác động đến bài toán kinh doanh ra sao? Chỉ rõ điểm gãy và rủi ro.
   * **Now What:** Hành động cụ thể cần làm ngay kèm người phụ trách và thời hạn.
3. **Sự đồng hành của AI PM Klaus:**
   Trong mọi phiên trao đổi về sản phẩm, Klaus luôn xuất hiện ở cuối để phản biện sắc bén và cung cấp bộ ba Evidence kiểm chứng (Product Benchmark, Research Paper, Incubator Idea).
