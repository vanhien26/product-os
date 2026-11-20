#!/usr/bin/env python3
"""
Công cụ tính điểm ưu tiên sáng kiến sản phẩm theo mô hình RICE.
RICE Score = (Reach * Impact * Confidence) / Effort
"""

import sys

def calculate_rice(reach, impact, confidence_pct, effort_weeks):
    """
    - Reach: Số người dùng tiếp cận mỗi tháng
    - Impact: 3 (Rất lớn), 2 (Lớn), 1 (Vừa), 0.5 (Nhỏ), 0.25 (Rất nhỏ)
    - Confidence: 100% (Đầy đủ dữ liệu), 80% (Có số liệu tương đồng), 50% (Giả định)
    - Effort: Số tuần phát triển của 1 kỹ sư (Person-weeks)
    """
    if effort_weeks <= 0:
        return 0
    confidence = confidence_pct / 100.0
    return (reach * impact * confidence) / effort_weeks

def main():
    print("\n" + "="*70)
    print(" BẢNG XẾP HẠNG ƯU TIÊN SÁNG KIẾN (RICE SCORING ENGINE)")
    print("="*70)

    initiatives = [
        {"name": "Bộ tính toán tiết kiệm chi phí (Calculator)", "reach": 45000, "impact": 2.0, "conf": 80, "effort": 2},
        {"name": "Tối ưu form đăng ký 1 chạm (Quick Signup)", "reach": 30000, "impact": 3.0, "conf": 90, "effort": 3},
        {"name": "Trợ lý AI gợi ý gói học tự động", "reach": 15000, "impact": 2.0, "conf": 50, "effort": 4},
        {"name": "Thông báo nhắc nhở ngày học qua Zalo/Email", "reach": 20000, "impact": 1.0, "conf": 70, "effort": 1},
    ]

    for item in initiatives:
        item["rice"] = calculate_rice(item["reach"], item["impact"], item["conf"], item["effort"])

    # Xếp hạng theo RICE giảm dần
    initiatives.sort(key=lambda x: x["rice"], reverse=True)

    print(f"{'HẠNG':<5} | {'TÊN SÁNG KIẾN':<40} | {'REACH':>7} | {'EFFORT':>6} | {'RICE SCORE':>10}")
    print("-" * 70)
    for idx, item in enumerate(initiatives, 1):
        print(f"#{idx:<4} | {item['name'][:40]:<40} | {item['reach']:>7,} | {item['effort']:>4} tuần | {item['rice']:>10.1f}")
    print("="*70 + "\n")

if __name__ == "__main__":
    main()
