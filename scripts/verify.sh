#!/usr/bin/env bash
# ==============================================================================
# PRODUCT OS - VERIFY (smoke test toàn bộ kernel, non-destructive)
# Chạy: ./scripts/verify.sh
# Không reset DB, không ghi dữ liệu - chỉ kiểm tra script chạy được.
# ==============================================================================

set -u
cd "$(dirname "$0")/.."

VPY="./.venv/bin/python"
PASS=0; FAIL=0

ok()   { PASS=$((PASS+1)); printf "  [PASS] %s\n" "$1"; }
bad()  { FAIL=$((FAIL+1)); printf "  [FAIL] %s\n" "$1"; }

if [ ! -x "$VPY" ]; then
    echo "[!] Chưa có .venv. Chạy ./setup.sh trước."
    exit 1
fi

echo "========================================================================"
echo " PRODUCT OS - VERIFY SMOKE TEST"
echo "========================================================================"

# 1. Data Mart tồn tại
if [ -f "07_ANALYTICS/data/analytics.sqlite" ]; then
    ok "analytics.sqlite tồn tại"
else
    bad "analytics.sqlite chưa tồn tại - chạy ./setup.sh"
fi

# 2. query_analytics --check-dataset
if $VPY scripts/query_analytics.py --check-dataset >/dev/null 2>&1; then
    ok "query_analytics.py --check-dataset"
else
    bad "query_analytics.py --check-dataset"
fi

# 3. prioritize_initiatives (fallback demo)
if $VPY scripts/prioritize_initiatives.py >/dev/null 2>&1; then
    ok "prioritize_initiatives.py"
else
    bad "prioritize_initiatives.py"
fi

# 4. track_decisions --list
if $VPY scripts/track_decisions.py --list >/dev/null 2>&1; then
    ok "track_decisions.py --list"
else
    bad "track_decisions.py --list"
fi

# 5. check_knowledge_freshness
if $VPY scripts/check_knowledge_freshness.py >/dev/null 2>&1; then
    ok "check_knowledge_freshness.py"
else
    bad "check_knowledge_freshness.py"
fi

# 6. check_knowledge_conflicts
if $VPY scripts/check_knowledge_conflicts.py >/dev/null 2>&1; then
    ok "check_knowledge_conflicts.py"
else
    bad "check_knowledge_conflicts.py"
fi

# 7. guard_vocabulary --all
if $VPY scripts/guard_vocabulary.py --all >/dev/null 2>&1; then
    ok "guard_vocabulary.py --all"
else
    bad "guard_vocabulary.py --all (có vi phạm từ ngữ/dấu gạch)"
fi

# 8. validate_evidence với evidence mẫu tối thiểu hợp lệ
EV_TMP=$(mktemp /tmp/product_os_evidence.XXXXXX.json)
cat > "$EV_TMP" <<'EOF'
{"as_of":"2020-01-01","claims":[{"id":"c1","claim":"smoke","source":"https://example.com","period":"2020-01-01/2020-01-02","evidence_type":"fact","confidence":"high","value":1}]}
EOF
if $VPY scripts/validate_evidence.py "$EV_TMP" >/dev/null 2>&1; then
    ok "validate_evidence.py"
else
    bad "validate_evidence.py"
fi
rm -f "$EV_TMP"

# 9. ab_test_evaluator import + chạy demo không tham số
if $VPY scripts/lib/ab_test_evaluator.py >/dev/null 2>&1; then
    ok "ab_test_evaluator.py"
else
    bad "ab_test_evaluator.py"
fi

# 10. YAML configs parse được
if $VPY - <<'PYEOF' >/dev/null 2>&1
import yaml, glob, sys
files = ["config.yaml"] + glob.glob("00_HARNESS_CORE/*.yaml") + glob.glob("packs/*/*.yaml")
for f in files:
    if "event_map.yaml" in f:
        continue  # instance config, có thể không tồn tại
    yaml.safe_load(open(f, encoding="utf-8"))
PYEOF
then
    ok "YAML configs hợp lệ"
else
    bad "YAML configs có lỗi parse"
fi

# 11. Mọi script Python compile được (bao gồm packs/ adapters)
if $VPY -m compileall -q scripts/ packs/ _template_pack/ 07_ANALYTICS/ >/dev/null 2>&1; then
    ok "Python scripts compile"
else
    bad "Có script Python lỗi syntax"
fi

# 12. check_project_state: exit 0 (đã instantiate) hoặc 2 (template) đều hợp lệ
if $VPY scripts/check_project_state.py >/dev/null 2>&1; then
    ok "check_project_state.py (đã instantiate)"
else
    RC=$?
    if [ "$RC" -eq 2 ]; then
        ok "check_project_state.py (template state)"
    else
        bad "check_project_state.py lỗi đọc config"
    fi
fi

# 13. Regression test data pipeline (không gọi API, không ghi DB)
if $VPY scripts/test_data_pipeline.py >/dev/null 2>&1; then
    ok "test_data_pipeline.py"
else
    bad "test_data_pipeline.py (data pipeline regression)"
fi

# 14. Unit tests cho core (probe, intake seed, MCP server)
if $VPY -m unittest discover -s tests >/dev/null 2>&1; then
    ok "unittest (tests/test_core.py)"
else
    bad "unittest (tests/test_core.py)"
fi

# 15. Secret leak scanner (chặn rò rỉ plaintext token/private key)
if $VPY scripts/check_secrets_leak.py >/dev/null 2>&1; then
    ok "check_secrets_leak.py"
else
    bad "check_secrets_leak.py (phát hiện plaintext secret)"
fi

echo "========================================================================"
echo " KẾT QUẢ: $PASS PASS - $FAIL FAIL"
echo "========================================================================"
[ "$FAIL" -eq 0 ]
