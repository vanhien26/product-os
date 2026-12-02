#!/usr/bin/env python3
"""
Đánh giá ý nghĩa thống kê của A/B Test (Two-proportion Z-test).
Không phụ thuộc thư viện ngoài, chỉ dùng thư viện chuẩn Python (math).
"""

import math
import sys

def normal_cdf(z):
    """Tính hàm phân phối tích lũy chuẩn tắc CDF xấp xỉ."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))

def evaluate_ab_test(visitors_a, conversions_a, visitors_b, conversions_b):
    cvr_a = conversions_a / visitors_a
    cvr_b = conversions_b / visitors_b
    lift_pct = ((cvr_b - cvr_a) / cvr_a) * 100

    # Tỷ lệ chuyển đổi gộp (Pooled proportion)
    pooled_p = (conversions_a + conversions_b) / (visitors_a + visitors_b)
    se = math.sqrt(pooled_p * (1 - pooled_p) * (1/visitors_a + 1/visitors_b))

    if se == 0:
        return None

    z_score = (cvr_b - cvr_a) / se
    p_value = 2 * (1 - normal_cdf(abs(z_score)))
    is_significant = p_value < 0.05

    return {
        "cvr_a_pct": cvr_a * 100,
        "cvr_b_pct": cvr_b * 100,
        "lift_pct": lift_pct,
        "z_score": z_score,
        "p_value": p_value,
        "is_significant": is_significant
    }

def main():
    print("\n" + "="*65)
    print(" CÔNG CỤ ĐÁNH GIÁ KẾT QUẢ A/B TEST (TWO-PROPORTION Z-TEST)")
    print("="*65)

    # Ví dụ thử nghiệm mẫu: Nhóm A (Gốc) vs Nhóm B (Mới)
    visitors_a, conv_a = 5000, 320   # CVR A = 6.4%
    visitors_b, conv_b = 5100, 415   # CVR B = 8.1%

    res = evaluate_ab_test(visitors_a, conv_a, visitors_b, conv_b)

    print(f" [*] Nhóm A (Kiểm soát) : {conv_a:,} chuyển đổi / {visitors_a:,} lượt xem (CVR: {res['cvr_a_pct']:.2f}%)")
    print(f" [*] Nhóm B (Thử nghiệm): {conv_b:,} chuyển đổi / {visitors_b:,} lượt xem (CVR: {res['cvr_b_pct']:.2f}%)")
    print("-" * 65)
    print(f" [+] Tỷ lệ tăng trưởng (Lift) : {res['lift_pct']:+.2f}%")
    print(f" [+] Chỉ số P-Value            : {res['p_value']:.4f}")
    
    if res["is_significant"]:
        print(" [✓] KẾT LUẬN: ĐẠT Ý NGHĨA THỐNG KÊ (Độ tin cậy > 95%). Nhóm B thắng!")
    else:
        print(" [!] KẾT LUẬN: CHƯA ĐẠT Ý NGHĨA THỐNG KÊ. Cần chạy thêm mẫu kiểm thử.")
    print("="*65 + "\n")

if __name__ == "__main__":
    main()
