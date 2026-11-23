#!/usr/bin/env python3
"""
PRODUCT OS - PROJECT INTAKE (interactive setup).

Khi instantiate template cho một dự án mới, script này hỏi đủ thông tin cần thiết
rồi điền vào config.yaml + copy event map mẫu. Agent chạy script này và trả lời
các câu hỏi cùng người dùng - KHÔNG tự ý bịa thông tin.

Nguyên tắc bảo mật:
  - Credentials (service account JSON) KHÔNG BAO GIỜ nhập vào repo.
    Script chỉ hỏi ĐƯỜNG DẪN file và kiểm tra file tồn tại.
  - Giá trị nhạy cảm (property ID, site URL) là config, không phải secret.

Usage:
    ./.venv/bin/python scripts/init_project.py            # interactive
    ./.venv/bin/python scripts/init_project.py --yes      # dùng default/enter cho mọi câu
"""

import argparse
import shutil
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("[!] Thiếu pyyaml. Chạy ./setup.sh trước.")
    sys.exit(1)

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "config.yaml"
EVENT_MAP_EXAMPLE = REPO_ROOT / "packs" / "web-analytics" / "ga4_event_map.example.yaml"
EVENT_MAP_TARGET = REPO_ROOT / "packs" / "web-analytics" / "ga4_event_map.yaml"


AUTO = False  # --yes: dùng default cho mọi câu hỏi


def ask(prompt: str, default: str = "", required: bool = False) -> str:
    suffix = f" [{default}]" if default else ""
    if AUTO:
        return default
    while True:
        val = input(f"{prompt}{suffix}: ").strip()
        if not val and default:
            return default
        if not val and required:
            print("    -> Bắt buộc nhập.")
            continue
        return val


def ask_yn(prompt: str, default: bool = True) -> bool:
    if AUTO:
        return default
    suffix = " [Y/n]" if default else " [y/N]"
    val = input(f"{prompt}{suffix}: ").strip().lower()
    if not val:
        return default
    return val in ("y", "yes", "có")


def ask_int(prompt: str, default: int = 0) -> int:
    val = ask(prompt, str(default) if default else "")
    try:
        return int(val)
    except ValueError:
        return default


def check_file(prompt: str, env_hint: str) -> str:
    """Hỏi đường dẫn credentials, kiểm tra tồn tại - KHÔNG đọc nội dung."""
    path = "" if AUTO else ask(f"{prompt} (đường dẫn file JSON, để trống nếu dùng CSV export)")
    if not path:
        return ""
    p = Path(path).expanduser()
    if p.is_file():
        print(f"    -> OK: file tồn tại ({p}). Nhớ export env var khi chạy ingest.")
    else:
        print(f"    -> CẢNH BÁO: không thấy file '{p}'. Kiểm tra lại đường dẫn.")
    print(f"    -> Ghi nhớ export: {env_hint}={path}")
    return str(p)


def main() -> int:
    parser = argparse.ArgumentParser(description="Product OS project intake")
    parser.add_argument("--yes", action="store_true", help="Dùng giá trị mặc định cho mọi câu hỏi")
    args = parser.parse_args()
    global AUTO
    AUTO = args.yes

    print("=" * 72)
    print(" PRODUCT OS - PROJECT INTAKE")
    print(" Trả lời đủ các mục để hệ thống sẵn sàng vận hành.")
    print(" Credentials: chỉ cung cấp ĐƯỜNG DẪN file, không dán nội dung.")
    print("=" * 72)

    # ---------- 1. PROJECT INFORMATION ----------
    print("\n[1/5] THÔNG TIN DỰ ÁN")
    name = ask("Tên dự án", "[Ten du an]", required=True)
    domain = ask("Domain nghiệp vụ", "[domain-nghiep-vu]", required=True)
    desc = ask("Mô tả ngắn", "[Mo ta du an]")
    owner = ask("Owner / người phụ trách", "[Ten / vai tro]")

    # ---------- 2. NORTH STAR & FUNNEL ----------
    print("\n[2/5] NORTH STAR & PHỄU CHUYỂN ĐỔI")
    ns_name = ask("North Star Metric (tên chỉ số)", "[Ten chi so muc tieu]")
    ns_target = ask_int("Target cuối kỳ (số)", 0)
    ns_baseline = ask_int("Baseline hiện tại (số)", 0)

    print("  Định nghĩa 4 bước funnel (tên hiển thị, có thể sửa sau trong config.yaml):")
    f1 = ask("  Bước 1 - Lượt tiếp cận", "Luot truy cap")
    f2 = ask("  Bước 2 - Tương tác", "Tuong tac sau")
    f3 = ask("  Bước 3 - Chuyển đổi", "Chuyen doi chinh")
    f4 = ask("  Bước 4 - Giá trị", "Phat sinh gia tri")

    # ---------- 3. GOOGLE SERVICES ----------
    print("\n[3/5] GOOGLE SERVICES (GA4 / GSC / GTM)")
    ga4_enabled = ask_yn("Dự án có dùng GA4?", True)
    ga4_prop = ask("  GA4 Property ID (số)", "") if ga4_enabled else ""
    ga4_cred = check_file("  Đường dẫn service account JSON cho GA4", "GA4_CREDENTIALS_PATH") if ga4_enabled else ""

    gsc_enabled = ask_yn("Dự án có dùng GSC (Search Console)?", True)
    gsc_site = ask("  GSC site URL (sc-domain:... hoặc https://...)", "") if gsc_enabled else ""
    gsc_cred = check_file("  Đường dẫn service account JSON cho GSC", "GSC_CREDENTIALS_PATH") if gsc_enabled else ""

    gtm_enabled = ask_yn("Dự án có dùng GTM?", True)
    gtm_id = ask("  GTM Container ID (GTM-XXXXXX)", "") if gtm_enabled else ""

    # ---------- 4. DOMAIN PACK ----------
    print("\n[4/5] DOMAIN PACK")
    is_web = ask_yn("Đây có phải dự án web dùng GA4/GSC/GTM?", True)
    if is_web:
        domain_pack = "packs/web-analytics"
        print(f"    -> Dùng pack baseline: {domain_pack}")
    else:
        domain_pack = ask("Đường dẫn domain pack (để trống nếu chưa có)", "")
        print("    -> Tạo pack sau bằng: cp -r _template_pack packs/<ten>")

    # ---------- 5. GHI CONFIG (token replacement, giữ nguyên comments) ----------
    print("\n[5/5] GHI CẤU HÌNH")

    if not CONFIG_PATH.is_file():
        print(f"[!] Không thấy {CONFIG_PATH}")
        sys.exit(1)

    text = CONFIG_PATH.read_text(encoding="utf-8")
    if "{{" not in text:
        backup = CONFIG_PATH.with_suffix(".yaml.bak")
        shutil.copy2(CONFIG_PATH, backup)
        print(f"    -> Config đã được điền trước đó. Backup -> {backup.name}")
        print("    -> Điền lại thủ công hoặc khôi phục token từ git.")
        sys.exit(0)

    # Token string -> giá trị hiển thị (giữ trong ngoặc kép)
    str_tokens = {
        "PROJECT_NAME": name,
        "PROJECT_DOMAIN": domain,
        "PROJECT_DESCRIPTION": desc,
        "PROJECT_OWNER": owner,
        "DOMAIN_PACK": domain_pack or "",
        "NORTH_STAR_NAME": ns_name,
        "SECONDARY_METRIC_1": "[Chỉ số phụ 1 - điền sau]",
        "SECONDARY_METRIC_2": "[Chỉ số phụ 2 - điền sau]",
        "FUNNEL_STAGE_1": f1,
        "FUNNEL_STAGE_2": f2,
        "FUNNEL_STAGE_3": f3,
        "FUNNEL_STAGE_4": f4,
        "GA4_PROPERTY_ID": ga4_prop,
        "GSC_SITE_URL": gsc_site,
        "GTM_CONTAINER_ID": gtm_id,
    }
    # Token số/bool -> thay cả cụm "..." thành giá trị trần để ra đúng kiểu YAML
    raw_tokens = {
        "NORTH_STAR_TARGET": str(ns_target),
        "NORTH_STAR_BASELINE": str(ns_baseline),
        "GA4_ENABLED": "true" if ga4_enabled else "false",
        "GA4_INGEST_METHOD": "api" if ga4_enabled else "none",
        "GSC_ENABLED": "true" if gsc_enabled else "false",
        "GSC_INGEST_METHOD": "api" if gsc_enabled else "none",
        "GTM_ENABLED": "true" if gtm_enabled else "false",
    }

    for token, val in str_tokens.items():
        text = text.replace(f'"{{{{{token}}}}}"', f'"{val}"')
    for token, val in raw_tokens.items():
        text = text.replace(f'"{{{{{token}}}}}"', val)

    # Nếu nguồn nào tắt, điền method none cho nhất quán
    CONFIG_PATH.write_text(text, encoding="utf-8")
    try:
        yaml.safe_load(text)
        print(f"[+] Đã ghi {CONFIG_PATH.relative_to(REPO_ROOT)} (YAML hợp lệ)")
    except yaml.YAMLError as e:
        print(f"[!] YAML sau khi điền có lỗi: {e}")
        sys.exit(1)

    # Copy event map mẫu nếu chưa có
    if EVENT_MAP_EXAMPLE.is_file() and not EVENT_MAP_TARGET.exists():
        shutil.copy2(EVENT_MAP_EXAMPLE, EVENT_MAP_TARGET)
        print(f"[+] Đã tạo {EVENT_MAP_TARGET.relative_to(REPO_ROOT)} từ mẫu")
        print("    -> ĐIỀN event/feature thật của dự án vào file này trước khi ingest GA4.")

    # Nhắc credentials env vars nếu có đường dẫn
    creds = []
    if ga4_cred:
        creds.append(f"export GA4_CREDENTIALS_PATH={ga4_cred}")
    if gsc_cred:
        creds.append(f"export GSC_CREDENTIALS_PATH={gsc_cred}")

    print("\n" + "=" * 72)
    print(" INTAKE HOÀN TẤT - CHECKLIST TIẾP THEO:")
    print("=" * 72)
    print(" 1. Điền packs/web-analytics/ga4_event_map.yaml (event GA4 -> funnel)")
    if creds:
        print(" 2. Export credentials trong shell trước khi ingest:")
        for c in creds:
            print(f"      {c}")
    print(" 3. Chạy ingest thử:")
    print("      ./.venv/bin/python packs/web-analytics/ingest_ga4_api.py --days 7")
    print("      ./.venv/bin/python packs/web-analytics/ingest_gsc_api.py --days 30")
    print(" 4. Verify: ./scripts/verify.sh")
    print(" 5. Copy STRATEGY_TEMPLATE.md -> STRATEGY_<NAM>.md và điền OKR thật")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
