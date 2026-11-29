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
import json
import re
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime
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


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")
    return slug or "core_funnel"


def seed_dim_features(db_path: Path, raw_features: str, project_name: str) -> int:
    """Seed các tính năng ban đầu vào dim_features để thoát trạng thái 0 feature sau intake."""
    if not db_path.is_file():
        return 0
    items = [x.strip() for x in raw_features.split(",") if x.strip()] if raw_features else []
    if not items:
        items = [f"{project_name} Core Funnel" if project_name and not project_name.startswith("[") else "Core Funnel"]

    today = datetime.now().strftime("%Y-%m-%d")
    conn = sqlite3.connect(db_path)
    inserted = 0
    try:
        for idx, label in enumerate(items):
            fid = "core_funnel" if not raw_features.strip() and idx == 0 else _slugify(label)
            cur = conn.execute(
                """INSERT OR IGNORE INTO dim_features
                   (feature_id, feature_name, category, zone, status, created_at)
                   VALUES (?, ?, 'core', 'foundation', 'active', ?)""",
                (fid, label, today),
            )
            inserted += cur.rowcount
        conn.commit()
    except sqlite3.Error as e:
        print(f"[!] Không thể seed dim_features: {e}")
    finally:
        conn.close()
    return inserted


def main() -> int:
    parser = argparse.ArgumentParser(description="Product OS project intake")
    parser.add_argument("--yes", action="store_true", help="Dùng giá trị mặc định cho mọi câu hỏi")
    parser.add_argument("--skip-scan", action="store_true", help="Không scan website sau intake")
    args = parser.parse_args()
    global AUTO
    AUTO = args.yes

    print("=" * 72)
    print(" PRODUCT OS - PROJECT INTAKE")
    print(" Trả lời đủ các mục để hệ thống sẵn sàng vận hành.")
    print(" Credentials: chỉ cung cấp ĐƯỜNG DẪN file, không dán nội dung.")
    print("=" * 72)

    # ---------- 1. PROJECT INFORMATION ----------
    print("\n[1/7] THÔNG TIN DỰ ÁN")
    name = ask("Tên dự án", "[Ten du an]", required=True)
    domain = ask("Domain nghiệp vụ", "[domain-nghiep-vu]", required=True)
    website_url = ask("URL website công khai (https://...)", "",
                      required=not args.skip_scan and not AUTO)
    desc = ask("Mô tả ngắn", "[Mo ta du an]")
    owner = ask("Owner / người phụ trách", "[Ten / vai tro]")

    # ---------- 2. NORTH STAR & FUNNEL ----------
    print("\n[2/7] NORTH STAR & PHỄU CHUYỂN ĐỔI")
    ns_name = ask("North Star Metric (tên chỉ số)", "[Ten chi so muc tieu]")
    ns_target = ask_int("Target cuối kỳ (số)", 0)
    ns_baseline = ask_int("Baseline hiện tại (số)", 0)

    print("  Định nghĩa 4 bước funnel (tên hiển thị, có thể sửa sau trong config.yaml):")
    f1 = ask("  Bước 1 - Lượt tiếp cận", "Luot truy cap")
    f2 = ask("  Bước 2 - Tương tác", "Tuong tac sau")
    f3 = ask("  Bước 3 - Chuyển đổi", "Chuyen doi chinh")
    f4 = ask("  Bước 4 - Giá trị", "Phat sinh gia tri")

    print("  Từ khóa seed cho dim_search_demand (ngoài số liệu GSC tự nhiên):")
    sd_keywords = ask("  Danh sách keyword mục tiêu, phân cách bởi dấu phẩy (để trống nếu chưa có)", "")
    features_raw = ask("  Các tính năng/luồng chính cần theo dõi, phân cách dấu phẩy (để trống = core_funnel)", "")

    # ---------- 3. GOOGLE SERVICES ----------
    print("\n[3/7] GOOGLE SERVICES (GA4 / GSC / GTM)")
    ga4_enabled = ask_yn("Dự án có dùng GA4?", True)
    ga4_prop = ask("  GA4 Property ID (số)", "") if ga4_enabled else ""
    ga4_mid = ask("  GA4 Measurement ID (G-XXXXXXX, lấy trong GA4 > Data Streams)", "") if ga4_enabled else ""
    ga4_tz = ask("  GA4 timezone của property (vd: Asia/Saigon, Asia/Ho_Chi_Minh)", "") if ga4_enabled else ""
    ga4_cur = ask("  GA4 currency của property (vd: VND, USD, EUR)", "VND") if ga4_enabled else ""
    ga4_cred = check_file("  Đường dẫn service account JSON cho GA4", "GA4_CREDENTIALS_PATH") if ga4_enabled else ""
    ga4_sa = ask("  Email service account GA4 (dạng xxx@yyy.iam.gserviceaccount.com, để trống nếu chưa có)", "") if ga4_enabled else ""

    gsc_enabled = ask_yn("Dự án có dùng GSC (Search Console)?", True)
    gsc_site = ask("  GSC site URL (sc-domain:... hoặc https://...)", "") if gsc_enabled else ""
    # Suy ra property_type từ site_url, cho phép sửa
    gsc_ptype_default = "domain" if gsc_site.startswith("sc-domain:") else "url_prefix"
    gsc_ptype = ask(f"  GSC property type ({gsc_ptype_default})", gsc_ptype_default) if gsc_enabled else ""
    gsc_cred = check_file("  Đường dẫn service account JSON cho GSC", "GSC_CREDENTIALS_PATH") if gsc_enabled else ""
    gsc_sa = ask("  Email service account GSC (dạng xxx@yyy.iam.gserviceaccount.com, để trống nếu chưa có)", "") if gsc_enabled else ""

    gtm_enabled = ask_yn("Dự án có dùng GTM?", True)
    gtm_id = ask("  GTM Container ID (GTM-XXXXXX)", "") if gtm_enabled else ""
    gtm_export = ""
    if gtm_enabled:
        gtm_export = ask("  Đường dẫn file container export JSON (để trống nếu chưa export; để NGOÀI repo)", "")

    ai_visibility_goal = ask_yn("  GEO/AI citation là mục tiêu đo lường của dự án?", False)
    print("  AI citations (ghi nhận nguồn và trạng thái; không chặn onboarding):")
    bing_enabled = ask_yn("  Có Bing Webmaster Tools?", False)
    bing_site = ask("    Site URL trong Bing Webmaster Tools", "") if bing_enabled else ""
    bing_verified = ask_yn("    Site đã được xác minh?", False) if bing_enabled else False
    bing_ai_export = ask("    Đường dẫn file xuất AI Performance (để trống nếu chưa có)", "") if bing_enabled else ""
    clarity_enabled = ask_yn("  Có Microsoft Clarity?", False)
    clarity_project = ask("    Clarity project ID", "") if clarity_enabled else ""
    clarity_ai_verified = ask_yn("    Domain AI Visibility đã được xác minh?", False) if clarity_enabled else False

    meta_ads_enabled = ask_yn("  Có chạy Meta Ads (Facebook/Instagram Ads)?", False)
    meta_ad_account_id = ask("    Meta Ad Account ID (vd: act_123456789)", "") if meta_ads_enabled else ""
    meta_ads_access_mode = ask("    Chế độ truy cập Meta Ads (read_only | read_write_paused)", "read_only") if meta_ads_enabled else "read_only"

    # ---------- 4. BACKEND / CMS QUA MCP ----------
    print("\n[4/7] BACKEND / CMS (truy cập qua MCP)")
    backend_type = ask(
        "  Backend/CMS của dự án (none | wordpress | woocommerce | strapi | haravan | sapo | custom)",
        "none")
    mcp_enabled = backend_type.strip().lower() not in ("", "none", "không", "ko")
    mcp_server = ""
    mcp_cred_env = ""
    if mcp_enabled:
        mcp_server = ask("  MCP server (command hoặc URL, vd: npx @scope/server hoặc https://...)", "")
        mcp_cred_env = ask("  Tên env var chứa credentials (vd: HARAVAN_ACCESS_TOKEN)", "")
        print("    -> Agent sẽ hỏi đường dẫn/cấu hình chi tiết của MCP server ở Bước onboarding tiếp theo.")

    # ---------- 5. PIPELINE INGEST ----------
    print("\n[5/7] PIPELINE INGEST")
    ga4_backfill = ask_int("  GA4 backfill days (lịch sử nạp lần đầu)", 30)
    gsc_backfill = ask_int("  GSC backfill days (lịch sử nạp lần đầu)", 90)
    ingest_cadence = ask("  Nhịp ingest định kỳ (daily | weekly | manual)", "daily")
    report_cadence = ask("  Nhịp báo cáo (weekly | monthly | on_demand)", "weekly")

    # ---------- 6. DOMAIN PACK ----------
    print("\n[6/7] DOMAIN PACK")
    is_web = ask_yn("Đây có phải dự án web dùng GA4/GSC/GTM?", True)
    if is_web:
        domain_pack = "packs/web-analytics"
        print(f"    -> Dùng pack baseline: {domain_pack}")
    else:
        domain_pack = ask("Đường dẫn domain pack (để trống nếu chưa có)", "")
        print("    -> Tạo pack sau bằng: cp -r _template_pack packs/<ten>")

    # ---------- 5. GHI CONFIG (token replacement, giữ nguyên comments) ----------
    print("\n[7/7] GHI CẤU HÌNH")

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
        "WEBSITE_URL": website_url,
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
        "GA4_MEASUREMENT_ID": ga4_mid,
        "GA4_TIMEZONE": ga4_tz,
        "GA4_CURRENCY": ga4_cur,
        "GA4_SA_EMAIL": ga4_sa,
        "GSC_SA_EMAIL": gsc_sa,
        "GSC_SITE_URL": gsc_site,
        "GSC_PROPERTY_TYPE": gsc_ptype,
        "GTM_CONTAINER_ID": gtm_id,
        "GTM_EXPORT_PATH": gtm_export,
        "BING_SITE_URL": bing_site,
        "BING_AI_EXPORT_PATH": bing_ai_export,
        "CLARITY_PROJECT_ID": clarity_project,
        "META_AD_ACCOUNT_ID": meta_ad_account_id,
        "META_ADS_ACCESS_MODE": meta_ads_access_mode,
        "SEARCH_DEMAND_KEYWORDS": sd_keywords,
        "BACKEND_TYPE": backend_type,
        "MCP_SERVER": mcp_server,
        "MCP_CREDENTIALS_ENV": mcp_cred_env,
    }
    # Token số/bool -> thay cả cụm "..." thành giá trị trần để ra đúng kiểu YAML
    raw_tokens = {
        "NORTH_STAR_TARGET": str(ns_target),
        "NORTH_STAR_BASELINE": str(ns_baseline),
        "GA4_BACKFILL_DAYS": str(ga4_backfill),
        "GSC_BACKFILL_DAYS": str(gsc_backfill),
        "GA4_ENABLED": "true" if ga4_enabled else "false",
        "GA4_INGEST_METHOD": "api" if ga4_enabled else "none",
        "GSC_ENABLED": "true" if gsc_enabled else "false",
        "GSC_INGEST_METHOD": "api" if gsc_enabled else "none",
        "GTM_ENABLED": "true" if gtm_enabled else "false",
        "BING_ENABLED": "true" if bing_enabled else "false",
        "BING_SITE_VERIFIED": "true" if bing_verified else "false",
        "CLARITY_ENABLED": "true" if clarity_enabled else "false",
        "CLARITY_AI_VERIFIED": "true" if clarity_ai_verified else "false",
        "META_ADS_ENABLED": "true" if meta_ads_enabled else "false",
        "AI_VISIBILITY_GOAL_ENABLED": "true" if ai_visibility_goal else "false",
        "MCP_ENABLED": "true" if mcp_enabled else "false",
        "INGEST_CADENCE": ingest_cadence,
        "REPORT_CADENCE": report_cadence,
    }

    for token, val in str_tokens.items():
        text = text.replace(f'"{{{{{token}}}}}"', json.dumps(val, ensure_ascii=False))
    for token, val in raw_tokens.items():
        text = text.replace(f'"{{{{{token}}}}}"', val)

    # Nếu nguồn nào tắt, điền method none cho nhất quán
    try:
        yaml.safe_load(text)
        CONFIG_PATH.write_text(text, encoding="utf-8")
        print(f"[+] Đã ghi {CONFIG_PATH.relative_to(REPO_ROOT)} (YAML hợp lệ)")
    except yaml.YAMLError as e:
        print(f"[!] YAML sau khi điền có lỗi: {e}")
        sys.exit(1)

    db_path = REPO_ROOT / "07_ANALYTICS" / "data" / "analytics.sqlite"
    seeded = seed_dim_features(db_path, features_raw, name)
    if seeded:
        print(f"[+] Đã seed {seeded} feature vào dim_features")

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
    step = 1
    print(f" {step}. Điền packs/web-analytics/ga4_event_map.yaml (event GA4 -> funnel)")
    step += 1
    if creds:
        print(f" {step}. Export credentials trong shell trước khi ingest:")
        for c in creds:
            print(f"      {c}")
        step += 1
    print(f" {step}. Chạy ingest thử:")
    print("      ./.venv/bin/python packs/web-analytics/ingest_ga4_api.py --days 7")
    print("      ./.venv/bin/python packs/web-analytics/ingest_gsc_api.py --days 30")
    step += 1
    print(f" {step}. Verify: ./scripts/verify.sh")
    step += 1
    print(f" {step}. Copy STRATEGY_TEMPLATE.md -> STRATEGY_<NAM>.md và điền OKR thật")
    print("=" * 72)
    if website_url and not args.skip_scan:
        print("\n[*] Bắt đầu scan website sau onboarding...")
        result = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "scan_web.py"),
             "--url", website_url], cwd=REPO_ROOT, check=False)
        if result.returncode:
            print("[!] Intake đã hoàn tất, nhưng scan thất bại. Chạy lại: product-os scan --url <URL>")
            return result.returncode
    elif not website_url:
        print("[i] Chưa có URL website. Khi có URL, chạy: product-os scan --url <URL>")
    if ai_visibility_goal and not (bing_verified or clarity_ai_verified):
        print("[!] Mục tiêu GEO đã bật nhưng chưa có Bing hoặc Clarity AI Visibility được xác minh.")
        print("    Báo cáo AI citation sẽ ghi thiếu nguồn, không hiển thị 0 citations.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
