#!/usr/bin/env python3
"""
Công cụ chấm điểm ưu tiên sáng kiến theo mô hình RICE.
RICE Score = (Reach * Impact * Confidence) / Effort

Nguồn dữ liệu đầu vào (theo thứ tự ưu tiên):
  1. --csv <file>: CSV với header: name,reach,impact,confidence,effort_weeks
  2. 08_DECISION_LOG/initiatives.json: mảng object cùng schema trên
  3. Không có input -> chạy bộ dữ liệu DEMO (luôn gắn nhãn SAMPLE)
"""

import argparse
import csv
import json
import sys
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
INITIATIVES_JSON = REPO_ROOT / "08_DECISION_LOG" / "initiatives.json"

SAMPLE_INITIATIVES = [
    {"name": "[SAMPLE] Tính năng tiện ích A", "reach": 45000, "impact": 2.0, "confidence": 80, "effort_weeks": 2},
    {"name": "[SAMPLE] Tối ưu onboarding B", "reach": 30000, "impact": 3.0, "confidence": 90, "effort_weeks": 3},
    {"name": "[SAMPLE] AI assistant C", "reach": 15000, "impact": 2.0, "confidence": 50, "effort_weeks": 4},
]


def calculate_rice(reach, impact, confidence_pct, effort_weeks):
    """
    - Reach: số người dùng tiếp cận mỗi tháng (hoặc đơn vị phù hợp domain)
    - Impact: 3 (rất lớn), 2 (lớn), 1 (vừa), 0.5 (nhỏ), 0.25 (rất nhỏ)
    - Confidence: 100 (dữ liệu đầy đủ), 80 (số liệu tương đồng), 50 (giả định)
    - Effort: person-weeks
    """
    if effort_weeks <= 0:
        return 0
    return (reach * impact * (confidence_pct / 100.0)) / effort_weeks


def load_initiatives(csv_path=None) -> tuple[list[dict], str]:
    if csv_path:
        items = []
        with open(csv_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                items.append({
                    "name": row["name"],
                    "reach": float(row["reach"]),
                    "impact": float(row["impact"]),
                    "confidence": float(row["confidence"]),
                    "effort_weeks": float(row["effort_weeks"]),
                })
        return items, f"CSV: {csv_path}"

    if INITIATIVES_JSON.is_file():
        data = json.loads(INITIATIVES_JSON.read_text(encoding="utf-8"))
        for it in data:
            it.setdefault("effort_weeks", it.pop("effort", 1))
        return data, f"JSON: {INITIATIVES_JSON.relative_to(REPO_ROOT)}"

    return [dict(i) for i in SAMPLE_INITIATIVES], "SAMPLE (không có initiatives.json/csv)"


def main():
    parser = argparse.ArgumentParser(description="Xếp hạng ưu tiên sáng kiến theo RICE")
    parser.add_argument("--csv", type=str, help="File CSV input (name,reach,impact,confidence,effort_weeks)")
    args = parser.parse_args()

    initiatives, source = load_initiatives(args.csv)
    if not initiatives:
        print("[!] Không có sáng kiến nào để chấm điểm.")
        return

    for item in initiatives:
        item["rice"] = calculate_rice(item["reach"], item["impact"], item["confidence"], item["effort_weeks"])
    initiatives.sort(key=lambda x: x["rice"], reverse=True)

    print("\n" + "=" * 95)
    print(" BẢNG XẾP HẠNG ƯU TIÊN SÁNG KIẾN (RICE SCORING)")
    print(f" Nguồn dữ liệu: {source}")
    if "SAMPLE" in source:
        print(" !! CẢNH BÁO: DỮ LIỆU DEMO - KHÔNG DÙNG ĐỂ QUYẾT ĐỊNH THỰC TẾ !!")
    print("=" * 95)
    print(f"{'HẠNG':<5} | {'TÊN SÁNG KIẾN':<40} | {'REACH':>8} | {'EFFORT':>7} | {'RICE':>10}")
    print("-" * 95)
    for idx, item in enumerate(initiatives, 1):
        print(f"#{idx:<4} | {item['name'][:40]:<40} | {item['reach']:>8,.0f} | "
              f"{item['effort_weeks']:>5}w | {item['rice']:>10.1f}")
    print("=" * 95 + "\n")


if __name__ == "__main__":
    main()
