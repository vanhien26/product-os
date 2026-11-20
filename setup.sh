#!/usr/bin/env bash
# ==============================================================================
# UNIVERSAL PRODUCT OS: 1-CLICK BOOTSTRAP SCRIPT
# ==============================================================================

set -e

echo "========================================================================"
echo "🚀 ĐANG KHỞI TẠO UNIVERSAL PRODUCT OS..."
echo "========================================================================"

# 1. Cấp quyền thực thi cho các script
chmod +x scripts/*.py scripts/lib/*.py 07_ANALYTICS/*.py

# 2. Khởi tạo Database SQLite Data Mart
echo "[*] Khởi tạo cơ sở dữ liệu phân tích SQLite..."
python3 07_ANALYTICS/init_db.py

# 3. Kiểm tra truy vấn thử nghiệm
echo "[*] Chạy thử nghiệm truy vấn phễu số liệu..."
python3 scripts/query_analytics.py --summary

echo "========================================================================"
echo "✅ HỆ ĐIỀU HÀNH PRODUCT OS ĐÃ SẴN SÀNG TẠI THƯ MỤC NÀY!"
echo "========================================================================"
echo "👉 Bước tiếp theo: Mở AI Agent (Cursor / Antigravity) và bắt đầu làm việc cùng Klaus!"
