#!/usr/bin/env bash
# ==============================================================================
# PRODUCT OS TEMPLATE: BOOTSTRAP SCRIPT
# Tạo .venv, cài dependency tối thiểu, khởi tạo Data Mart, verify scripts.
# ==============================================================================

set -e

echo "========================================================================"
echo " PRODUCT OS TEMPLATE - KHỞI TẠO"
echo "========================================================================"

# Ưu tiên Python 3.11+ (google-api libs cảnh báo EOL trên 3.9); fallback python3
PYTHON=""
for cand in python3.12 python3.11 python3; do
    if command -v "$cand" >/dev/null 2>&1; then PYTHON="$cand"; break; fi
done
[ -z "$PYTHON" ] && { echo "[!] Không tìm thấy python3"; exit 1; }
echo "[*] Dùng interpreter: $PYTHON ($($PYTHON --version 2>&1))"

if [ ! -d ".venv" ]; then
    echo "[*] Tạo virtualenv .venv..."
    $PYTHON -m venv .venv
fi

if [ ! -f ".venv/bin/python" ]; then
    echo "[!] Không tạo được .venv. Cài python3-venv hoặc chạy thủ công: python3 -m venv .venv"
    exit 1
fi

VPY="./.venv/bin/python"

echo "[*] Cài dependencies (pyyaml + google api clients)..."
$VPY -m pip install --quiet --upgrade pip
$VPY -m pip install --quiet pyyaml google-analytics-data google-api-python-client google-auth

chmod +x scripts/*.py scripts/lib/*.py 07_ANALYTICS/*.py 2>/dev/null || true

echo "[*] Khởi tạo cơ sở dữ liệu phân tích SQLite (chế độ empty)..."
$VPY 07_ANALYTICS/init_db.py

echo "[*] Chạy thử nghiệm truy vấn (sẽ báo EMPTY vì chưa có data)..."
$VPY scripts/query_analytics.py --summary || true

echo "[*] Kiểm tra vocabulary guard..."
$VPY scripts/guard_vocabulary.py --all || true

echo "========================================================================"
echo " PRODUCT OS TEMPLATE SẴN SÀNG."
echo "========================================================================"
echo "Bước tiếp theo:"
echo "  1. Điền config.yaml (Project Manifest)"
echo "  2. Tạo domain pack trong packs/ (xem _template_pack/README.md)"
echo "  3. Nạp dữ liệu thật qua data adapter -> 07_ANALYTICS/data/analytics.sqlite"
echo "  4. Demo nhanh: $VPY 07_ANALYTICS/init_db.py --reset --sample"
