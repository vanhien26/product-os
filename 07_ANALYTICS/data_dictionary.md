# TỪ ĐIỂN NGỮ NGHĨA DỮ LIỆU & ĐỊNH NGHĨA CHỈ SỐ (DATA DICTIONARY SSOT)

## 1. CÔNG THỨC TÍNH TOÁN CỐT LÕI
- **Tỷ lệ Tương tác (Engagement Rate):**
  $$\text{Engagement CVR} = \frac{\text{step\_2\_engagements}}{\text{step\_1\_visits}} \times 100\%$$
- **Tỷ lệ Chuyển đổi Hành động (Conversion Rate):**
  $$\text{Conversion CVR} = \frac{\text{step\_3\_conversions}}{\text{step\_2\_engagements}} \times 100\%$$
- **Tỷ lệ Chuyển đổi Toàn Phễu (End-to-End CVR):**
  $$\text{End-to-End CVR} = \frac{\text{step\_3\_conversions}}{\text{step\_1\_visits}} \times 100\%$$
- **Doanh thu trung bình trên mỗi lượt chuyển đổi (AOV):**
  $$\text{Average Order Value} = \frac{\text{revenue\_vnd}}{\text{step\_4\_value\_events}}$$

---

## 2. QUY CHUẨN ĐẶT TÊN BẢNG & TRƯỜNG DỮ LIỆU
- Bảng tiền tố `dim_`: Chứa thông tin mô tả thực thể (tính năng, từ khóa, người dùng).
- Bảng tiền tố `fact_`: Chứa số liệu định lượng ghi nhận theo thời gian (ngày, giờ, phiên giao dịch).
- View tiền tố `v_`: Chứa các bảng ảo đã tính toán sẵn công thức để truy vấn nhanh.
