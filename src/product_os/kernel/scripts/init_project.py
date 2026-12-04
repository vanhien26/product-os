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
    ./.venv/bin/python scripts/init_project.py            # interactive đầy đủ
    ./.venv/bin/python scripts/init_project.py --quick    # nhanh: 5 câu cốt lõi + scan ngay
    ./.venv/bin/python scripts/init_project.py --reconfigure  # sửa lại config đã điền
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

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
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


def seed_dim_features(db_path: Path, feature_specs: list[dict], project_name: str) -> int:
    """Seed các tính năng ban đầu vào dim_features để thoát trạng thái 0 feature sau intake.

    feature_specs: list dict {name, category, zone}; rỗng -> seed 1 core funnel mặc định.
    """
    if not db_path.is_file():
        return 0
    if not feature_specs:
        feature_specs = [{
            "name": f"{project_name} Core Funnel" if project_name and not project_name.startswith("[") else "Core Funnel",
            "feature_id": "core_funnel",
            "category": "core", "zone": "foundation",
        }]

    today = datetime.now().strftime("%Y-%m-%d")
    conn = sqlite3.connect(db_path)
    inserted = 0
    try:
        for spec in feature_specs:
            label = str(spec.get("name") or "").strip()
            if not label:
                continue
            fid = str(spec.get("feature_id") or "").strip() or _slugify(label)
            cur = conn.execute(
                """INSERT OR IGNORE INTO dim_features
                   (feature_id, feature_name, category, zone, status, created_at)
                   VALUES (?, ?, ?, ?, 'active', ?)""",
                (fid, label,
                 str(spec.get("category") or "core"),
                 str(spec.get("zone") or "foundation"), today),
            )
            inserted += cur.rowcount
        conn.commit()
    except sqlite3.Error as e:
        print(f"[!] Không thể seed dim_features: {e}")
    finally:
        conn.close()
    return inserted


def _collect_feature_specs(raw: str) -> list[dict]:
    """Parse 'Tên|category|zone, Tên2|cat2|zone2' thành specs cho dim_features.
    Thiếu category/zone -> hỏi bổ sung từng feature (Enter = default)."""
    specs: list[dict] = []
    for item in (raw or "").split(","):
        item = item.strip()
        if not item:
            continue
        parts = [p.strip() for p in item.split("|")]
        name = parts[0]
        category = parts[1] if len(parts) > 1 and parts[1] else ""
        zone = parts[2] if len(parts) > 2 and parts[2] else ""
        if not category:
            category = ask(
                f"    Category cho '{name}' (vd: onboarding, checkout, utility, retention)",
                "core")
        if not zone:
            zone = ask(
                f"    Zone cho '{name}' (foundation/transformation/incubation/harvest)",
                "foundation")
        specs.append({"name": name, "category": category or "core",
                      "zone": zone or "foundation"})
    return specs


def _probe_defaults() -> dict:
    """Quét nhanh repo chủ (nếu có) để gợi ý mặc định cho intake."""
    try:
        import probe_host_repo
        target = probe_host_repo.default_target()
        if target == REPO_ROOT:
            return {}
        res = probe_host_repo.probe_repo(target, max_files=150)
        sdks = set((res.get("analytics") or {}).get("sdks", {}).keys())
        rec = (res.get("recommendation") or {}).get("recommended_pack", "")
        return {"sdks": sdks, "recommended_pack": rec, "target": str(target)}
    except Exception:
        return {}


def main() -> int:
    parser = argparse.ArgumentParser(description="Product OS project intake")
    parser.add_argument("--yes", action="store_true", help="Dùng giá trị mặc định cho mọi câu hỏi")
    parser.add_argument("--quick", action="store_true", help="Chế độ nhanh: chỉ hỏi 5 thông tin cốt lõi")
    parser.add_argument("--reconfigure", action="store_true", help="Cập nhật lại config.yaml đã điền")
    parser.add_argument("--skip-scan", action="store_true", help="Không scan website sau intake")
    args = parser.parse_args()
    global AUTO
    AUTO = args.yes

    if not CONFIG_PATH.is_file():
        print(f"[!] Không thấy {CONFIG_PATH}")
        return 1

    text = CONFIG_PATH.read_text(encoding="utf-8")
    already_filled = "{{" not in text
    if already_filled and not args.reconfigure:
        print(f"[i] {CONFIG_PATH.relative_to(REPO_ROOT)} đã được điền trước đó.")
        print("    -> Chạy kèm --reconfigure để cập nhật lại (sẽ backup -> config.yaml.bak),")
        print("       hoặc sửa trực tiếp trong config.yaml.")
        return 0

    probe = {} if AUTO else _probe_defaults()
    detected_sdks = probe.get("sdks", set())

    print("=" * 72)
    print(" PRODUCT OS - PROJECT INTAKE" + (" (QUICK)" if args.quick else ""))
    if probe:
        print(f" Đã nhận diện repo chủ ({probe['target']}): SDK={', '.join(sorted(detected_sdks)) or 'chưa thấy'}")
    print(" Credentials: chỉ cung cấp ĐƯỜNG DẪN file, không dán nội dung.")
    print("=" * 72)

    # ---------- 1. PROJECT INFORMATION ----------
    print("\n[1/2] THÔNG TIN CỐT LÕI")
    name = ask("Tên dự án", "[Ten du an]", required=True)
    domain = ask("Domain nghiệp vụ", "[domain-nghiep-vu]", required=True)
    website_url = ask("URL website công khai (https://...)", "",
                      required=not args.skip_scan and not AUTO)

    desc = f"Product OS cho {name}"
    owner = "[Owner]"
    ns_name, ns_target, ns_baseline = "Conversions", 0, 0
    f1, f2, f3, f4 = "Luot truy cap", "Tuong tac sau", "Chuyen doi chinh", "Phat sinh gia tri"
    sd_keywords, features_raw = "", ""
    feature_specs: list[dict] = []
    attr_window_days, conv_definition = "7", "Đơn hàng/giao dịch thành công ghi nhận từ backend theo định nghĩa business của dự án"
    ga4_mid, ga4_tz, ga4_cur, ga4_cred, ga4_sa = "", "Asia/Ho_Chi_Minh", "VND", "", ""
    gsc_cred, gsc_sa = "", ""
    gtm_enabled = "gtm" in detected_sdks
    gtm_id, gtm_export = "", ""
    ai_visibility_goal = False
    bing_enabled, bing_site, bing_verified, bing_ai_export = False, "", False, ""
    clarity_enabled = "clarity" in detected_sdks
    clarity_project, clarity_ai_verified = "", False
    meta_ads_enabled = "meta_pixel" in detected_sdks
    meta_ad_account_id, meta_ads_access_mode = "", "read_only"
    google_ads_enabled = "google_ads" in detected_sdks
    google_ads_customer_id = ""
    google_ads_login_customer_id, google_ads_access_mode = "", "read_only"
    backend_type, mcp_enabled, mcp_server, mcp_cred_env = "none", False, "", ""
    ga4_backfill, gsc_backfill, ingest_cadence, report_cadence = 30, 90, "daily", "weekly"
    domain_pack = probe.get("recommended_pack") or "packs/web-analytics"

    print("\n[2/2] DỮ LIỆU ĐO LƯỜNG CƠ BẢN (để trống nếu chưa có)")
    ga4_prop = ask("GA4 Property ID (số, bỏ trống nếu chưa dùng)", "")
    ga4_enabled = bool(ga4_prop) or ("ga4" in detected_sdks)

    gsc_site = ask("GSC site URL (sc-domain:... hoặc https://..., bỏ trống nếu chưa dùng)", "")
    gsc_enabled = bool(gsc_site)
    gsc_ptype = "domain" if gsc_site.startswith("sc-domain:") else "url_prefix"

    configure_advanced = False if args.quick else ask_yn(
        "Cấu hình thêm mục nâng cao (North Star, 4 bước phễu, GTM, Meta Ads, AI Citation, Backend MCP)?", False
    )

    if configure_advanced:
        desc = ask("Mô tả ngắn", desc)
        owner = ask("Owner / người phụ trách", owner)
        ns_name = ask("North Star Metric (chỉ số mục tiêu chính)", ns_name)
        ns_target = ask_int("Target cuối kỳ (số)", 0)
        ns_baseline = ask_int("Baseline hiện tại (số)", 0)

        print("  4 bước funnel:")
        f1 = ask("  Bước 1 - Lượt tiếp cận", f1)
        f2 = ask("  Bước 2 - Tương tác", f2)
        f3 = ask("  Bước 3 - Chuyển đổi", f3)
        f4 = ask("  Bước 4 - Giá trị", f4)

        sd_keywords = ask("  Từ khóa mục tiêu (phân cách dấu phẩy, tùy chọn)", "")
        features_raw = ask(
            "  Tính năng chính theo dõi (phân cách dấu phẩy, tùy chọn; "
            "mỗi mục dạng 'Tên|category|zone')",
            "")
        feature_specs = _collect_feature_specs(features_raw)

        if ga4_enabled:
            ga4_mid = ask("  GA4 Measurement ID (G-XXXXXXX)", "")
            ga4_tz = ask("  GA4 timezone", ga4_tz)
            ga4_cur = ask("  GA4 currency", ga4_cur)
            ga4_cred = check_file("  Đường dẫn service account JSON GA4", "GA4_CREDENTIALS_PATH")
            ga4_sa = ask("  Email service account GA4", "")

        if gsc_enabled:
            gsc_ptype = ask(f"  GSC property type ({gsc_ptype})", gsc_ptype)
            gsc_cred = check_file("  Đường dẫn service account JSON GSC", "GSC_CREDENTIALS_PATH")
            gsc_sa = ask("  Email service account GSC", "")

        attr_window_days = ask("  Attribution window ads quy ước (số ngày, vd: 7)", attr_window_days)
        conv_definition = ask("  Định nghĩa 1 conversion chuẩn", conv_definition)

        gtm_enabled = ask_yn("  Dùng GTM?", gtm_enabled)
        if gtm_enabled:
            gtm_id = ask("  GTM Container ID (GTM-XXXXXX)", "")
            gtm_export = ask("  Đường dẫn GTM export JSON (NGOÀI repo)", "")

        ai_visibility_goal = ask_yn("  Theo dõi GEO / AI citation?", False)
        bing_enabled = ask_yn("  Có Bing Webmaster Tools?", False)
        if bing_enabled:
            bing_site = ask("    Site URL trong Bing", "")
            bing_verified = ask_yn("    Site đã xác minh?", False)
            bing_ai_export = ask("    Đường dẫn file AI Performance", "")
        clarity_enabled = ask_yn("  Có Microsoft Clarity?", clarity_enabled)
        if clarity_enabled:
            clarity_project = ask("    Clarity project ID", "")
            clarity_ai_verified = ask_yn("    Domain AI Visibility đã xác minh?", False)

        meta_ads_enabled = ask_yn("  Có chạy Meta Ads?", meta_ads_enabled)
        if meta_ads_enabled:
            meta_ad_account_id = ask("    Meta Ad Account ID (vd: act_123456789)", "")
            meta_ads_access_mode = ask("    Chế độ (read_only | read_write_paused)", "read_only")

        google_ads_enabled = ask_yn("  Có chạy Google Ads?", google_ads_enabled)
        if google_ads_enabled:
            google_ads_customer_id = ask("    Google Ads Customer ID (vd: 123-456-7890)", "")
            google_ads_login_customer_id = ask("    Login customer ID nếu đi qua MCC (bỏ trống nếu không)", "")
            google_ads_access_mode = ask("    Chế độ (read_only | read_write_paused)", "read_only")

        backend_type = ask(
            "  Backend/CMS (none | wordpress | woocommerce | strapi | haravan | sapo | custom)",
            "none")
        mcp_enabled = backend_type.strip().lower() not in ("", "none", "không", "ko")
        if mcp_enabled:
            mcp_server = ask("  MCP server (command hoặc URL)", "")
            mcp_cred_env = ask("  Tên env var credentials MCP", "")

        ga4_backfill = ask_int("  GA4 backfill days", 30)
        gsc_backfill = ask_int("  GSC backfill days", 90)
        ingest_cadence = ask("  Nhịp ingest (daily | weekly | manual)", "daily")
        report_cadence = ask("  Nhịp báo cáo (weekly | monthly | on_demand)", "weekly")

        if not ask_yn("Dùng domain pack web mặc định (packs/web-analytics)?", True):
            domain_pack = ask("Đường dẫn domain pack (để trống nếu chưa có)", "")

    # ---------- GHI CONFIG (token replacement hoặc reconfigure) ----------
    print("\n[*] Đang ghi cấu hình...")

    if already_filled and args.reconfigure:
        backup = CONFIG_PATH.with_suffix(".yaml.bak")
        shutil.copy2(CONFIG_PATH, backup)
        print(f"    -> Đã backup config cũ -> {backup.name}")
        cfg = yaml.safe_load(text) or {}
        cfg.setdefault("project", {}).update({
            "name": name, "domain": domain, "website_url": website_url,
            "description": desc, "owner": owner,
        })
        cfg["domain_pack"] = domain_pack or ""
        cfg.setdefault("metrics", {}).setdefault("north_star", {}).update({
            "name": ns_name, "target_annual": ns_target, "current_baseline": ns_baseline,
        })
        ds = cfg.setdefault("data_sources", {})
        ds.setdefault("ga4", {}).update({
            "enabled": ga4_enabled, "property_id": ga4_prop, "measurement_id": ga4_mid,
            "timezone": ga4_tz, "currency": ga4_cur, "service_account_email": ga4_sa,
        })
        ds.setdefault("gsc", {}).update({
            "enabled": gsc_enabled, "site_url": gsc_site, "property_type": gsc_ptype,
            "service_account_email": gsc_sa,
        })
        ds.setdefault("meta_ads", {}).update({
            "enabled": meta_ads_enabled, "ad_account_id": meta_ad_account_id,
            "access_mode": meta_ads_access_mode,
        })
        ds.setdefault("google_ads", {}).update({
            "enabled": google_ads_enabled, "customer_id": google_ads_customer_id,
            "login_customer_id": google_ads_login_customer_id,
            "access_mode": google_ads_access_mode,
        })
        ds.setdefault("mcp", {}).update({
            "enabled": mcp_enabled, "backend_type": backend_type,
            "server": mcp_server, "credentials_env": mcp_cred_env,
        })
        CONFIG_PATH.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
        print(f"[+] Đã cập nhật {CONFIG_PATH.relative_to(REPO_ROOT)} (YAML hợp lệ)")

    if already_filled and args.reconfigure:
        # Đã ghi config qua yaml.safe_dump ở trên
        pass
    else:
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
            "GOOGLE_ADS_CUSTOMER_ID": google_ads_customer_id,
            "GOOGLE_ADS_LOGIN_CUSTOMER_ID": google_ads_login_customer_id,
            "GOOGLE_ADS_ACCESS_MODE": google_ads_access_mode,
            "SEARCH_DEMAND_KEYWORDS": sd_keywords,
            "DATA_TIMEZONE": ga4_tz,
            "DATA_CURRENCY": ga4_cur,
            "ATTRIBUTION_WINDOW_DAYS": attr_window_days,
            "CONVERSION_DEFINITION": conv_definition,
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
            "GOOGLE_ADS_ENABLED": "true" if google_ads_enabled else "false",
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
    seeded = seed_dim_features(db_path, feature_specs, name)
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
        print(f" {step}. Lưu credentials bền vững (khuyến nghị dùng vault mã hóa):")
        print("      product-os secrets set GA4_CREDENTIALS_PATH   # hoặc GSC_CREDENTIALS_PATH / META_ACCESS_TOKEN")
        print("      Hoặc export tạm trên shell:")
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
