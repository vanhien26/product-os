#!/usr/bin/env bash
# ==============================================================================
# PRODUCT OS TEMPLATE: BOOTSTRAP SCRIPT
# Tạo .venv, cài dependency tối thiểu, khởi tạo Data Mart, verify scripts.
# ==============================================================================

set -e

echo "========================================================================"
echo " PRODUCT OS TEMPLATE - KHỞI TẠO"
echo "========================================================================"

# MCP server yêu cầu Python >= 3.10; ưu tiên 3.12/3.11, không fallback về 3.9
PYTHON=""
for cand in python3.12 python3.11 python3.10 python3; do
    if command -v "$cand" >/dev/null 2>&1; then
        if "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
            PYTHON="$cand"
            break
        fi
    fi
done
[ -z "$PYTHON" ] && { echo "[!] Cần Python >= 3.10 (MCP server không chạy trên 3.9). Cài python3.11 hoặc 3.12."; exit 1; }
echo "[*] Dùng interpreter: $PYTHON ($($PYTHON --version 2>&1))"

if [ -d ".venv" ] && [ -x ".venv/bin/python" ]; then
    if ! ./.venv/bin/python -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
        echo "[!] .venv hiện tại dùng Python < 3.10, không cài được mcp. Tạo lại .venv."
        rm -rf .venv
    fi
fi

if [ ! -d ".venv" ]; then
    echo "[*] Tạo virtualenv .venv..."
    $PYTHON -m venv .venv
fi

if [ ! -f ".venv/bin/python" ]; then
    echo "[!] Không tạo được .venv. Cài python3-venv hoặc chạy thủ công: python3 -m venv .venv"
    exit 1
fi

VPY="./.venv/bin/python"

echo "[*] Cài package product-os (editable) và toàn bộ dependencies từ pyproject.toml..."
$VPY -m pip install --quiet --upgrade pip
$VPY -m pip install --quiet -e .

if ! $VPY -c "import yaml, mcp" >/dev/null 2>&1; then
    echo "[!] Thiếu dependency bắt buộc (pyyaml/mcp). Kiểm tra log pip ở trên."
    exit 1
fi
if [ ! -x ".venv/bin/product-os" ]; then
    echo "[!] Không tạo được entrypoint product-os trong .venv/bin."
    exit 1
fi

KERNEL=src/product_os/kernel
chmod +x $KERNEL/scripts/*.py $KERNEL/scripts/lib/*.py $KERNEL/07_ANALYTICS/*.py 2>/dev/null || true

echo "[*] Khởi tạo cơ sở dữ liệu phân tích SQLite (chế độ empty)..."
$VPY $KERNEL/07_ANALYTICS/init_db.py

echo "[*] Chạy thử nghiệm truy vấn (sẽ báo EMPTY vì chưa có data)..."
$VPY $KERNEL/scripts/query_analytics.py --summary || true

echo "[*] Kiểm tra vocabulary guard..."
$VPY $KERNEL/scripts/guard_vocabulary.py --all

echo "[*] Kiểm tra entrypoint product-os..."
.venv/bin/product-os context >/dev/null 2>&1 && echo "  [OK] product-os context" || { echo "[!] product-os context lỗi"; exit 1; }

echo "[*] Chạy agent preflight..."
$VPY $KERNEL/scripts/agent_check.py --report

echo "========================================================================"
echo " PRODUCT OS TEMPLATE ĐÃ CÀI ĐẶT XONG."
echo "========================================================================"
echo "Lưu ý: preflight báo NOT READY là đúng với template (config còn token, dataset empty)."
echo "Bước tiếp theo:"
echo "  1. Điền config.yaml (Project Manifest) hoặc chạy: .venv/bin/product-os intake"
echo "  2. Tạo domain pack trong src/product_os/kernel/packs/ (xem src/product_os/kernel/_template_pack/README.md)"
echo "  3. Nạp dữ liệu thật qua data adapter -> src/product_os/kernel/07_ANALYTICS/data/analytics.sqlite"
echo "  4. Demo nhanh: $VPY $KERNEL/07_ANALYTICS/init_db.py --reset --sample"
echo "  5. Trước khi phân tích: .venv/bin/product-os agent-check"
echo "  6. Cài hook chặn từ ngữ: $VPY $KERNEL/scripts/guard_vocabulary.py --install-hook"
