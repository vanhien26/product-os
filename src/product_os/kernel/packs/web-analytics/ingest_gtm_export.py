#!/usr/bin/env python3
"""
DISCOVER GTM CONTAINER EXPORT -> draft ga4_event_map (pack web-analytics).

Script này KHÔNG ingest vào DB. Nó đọc file container export JSON của GTM
(GTM > Admin > Export Container), trích xuất danh sách event/measurement ID
thực tế đang cấu hình, rồi sinh file draft để người dùng review và chuyển
sang ga4_event_map.yaml.

Nguồn event names (theo thứ tự phát hiện):
  - Tag type "gaawe" (GA4 Event): param TEMPLATE key "eventName".
  - Tag type "gaawc" (GA4 Configuration): param "measurementId" -> G-XXXX.
  - Tag type "ua" (Universal Analytics Event): eventCategory/eventAction/
    eventLabel -> ghép thành "category/action/label".
  - Trigger type "customEvent": customEventFilter arg* -> ứng viên event name
    do codebase dataLayer.push() bắn vào.

Output: <ga4_event_map>.draft.yaml (mặc định
packs/web-analytics/ga4_event_map.draft.yaml) - KHÔNG phải file ingest đọc.
Script không đoán funnel: phần features/steps để trống, người dùng khai báo.

Usage:
    ./.venv/bin/python packs/web-analytics/ingest_gtm_export.py <export.json>
    ./.venv/bin/python packs/web-analytics/ingest_gtm_export.py            # đọc gtm.export_path trong config.yaml
    ./.venv/bin/python packs/web-analytics/ingest_gtm_export.py <export.json> --out /tmp/draft.yaml
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import yaml
except ImportError:
    print("[!] Thiếu pyyaml. Chạy ./setup.sh trước.")
    sys.exit(1)

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _ws import WS_ROOT
REPO_ROOT = WS_ROOT
CONFIG_PATH = REPO_ROOT / "config.yaml"
DEFAULT_OUT = WS_ROOT / "ga4_event_map.draft.yaml"

GA4_EVENT_TAG = "gaawe"
GA4_CONFIG_TAG = "gaawc"
UA_EVENT_TAG = "ua"
CUSTOM_EVENT_TRIGGER = "customEvent"

# Heuristic gợi ý vai trò funnel - chỉ là gợi ý, người dùng quyết định.
VALUE_EVENT_HINTS = {
    "purchase", "refund", "add_payment_info", "begin_checkout",
    "add_to_cart", "view_item", "select_item", "add_shipping_info",
}
CONVERSION_HINTS = {
    "sign_up", "login", "generate_lead", "submit_lead_form", "qualify_lead",
    "select_promotion", "view_promotion",
}
ENGAGEMENT_OR_BUILTIN = {
    "page_view", "session_start", "first_visit", "user_engagement",
    "scroll", "click", "file_download", "form_start", "form_submit",
    "video_start", "video_progress", "video_complete", "search", "share",
    "timing_complete", "view_search_results",
}


def _params(tag_or_trigger: dict) -> dict:
    """Flatten parameter[] -> {key: value} cho các key scalar (TEMPLATE/BOOLEAN...)."""
    out = {}
    for p in tag_or_trigger.get("parameter") or []:
        key = p.get("key")
        ptype = p.get("type")
        if not key:
            continue
        if ptype in ("TEMPLATE", "BOOLEAN", "INTEGER"):
            out[key] = p.get("value")
        elif ptype == "LIST":
            out[key] = p.get("list") or []
        elif ptype == "MAP":
            out[key] = p.get("map") or []
    return out


def _template_value(param_list, key: str):
    """Lấy value của param key trong danh sách parameter lồng (customEventFilter...)."""
    for p in param_list or []:
        if p.get("key") == key and p.get("type") in ("TEMPLATE", "BOOLEAN", "INTEGER"):
            return p.get("value")
    return None


def _collect_custom_event_names(trigger: dict) -> list:
    """customEventFilter: mỗi điều kiện có parameter arg0/arg1/arg2.

    arg0 là giá trị so sánh với {{_event}} (tức event name dataLayer push).
    Trả về mọi giá trị arg* khác rỗng - người dùng review lại.
    """
    names = []
    for cond in trigger.get("customEventFilter") or []:
        for p in cond.get("parameter") or []:
            if p.get("type") == "TEMPLATE" and p.get("value"):
                val = str(p["value"]).strip()
                # Bỏ biến GTM {{...}} - không phải literal event name
                if val and not (val.startswith("{{") and val.endswith("}}")):
                    names.append(val)
    return names


def discover(export: dict) -> dict:
    cv = export.get("containerVersion") or {}
    container = cv.get("container") or {}
    tags = cv.get("tag") or []
    triggers = cv.get("trigger") or []

    trigger_names = {t.get("triggerId"): t.get("name", "") for t in triggers}

    ga4_events = []
    ua_events = []
    measurement_ids = set()
    custom_event_triggers = []

    for tag in tags:
        ttype = tag.get("type")
        params = _params(tag)
        name = tag.get("name") or f"tag_{tag.get('tagId')}"
        paused = bool(tag.get("paused"))

        if ttype == GA4_EVENT_TAG:
            ev = params.get("eventName")
            mid_override = params.get("measurementIdOverride")
            if isinstance(mid_override, str) and mid_override.strip().startswith("G-"):
                measurement_ids.add(mid_override.strip())
            if isinstance(ev, str) and ev.strip():
                mid_ref = params.get("measurementId")
                ga4_events.append({
                    "event_name": ev.strip(),
                    "tag_name": name,
                    "tag_id": str(tag.get("tagId")),
                    "measurement_id_ref": mid_ref,
                    "paused": paused,
                    "firing_triggers": [
                        {"id": tid, "name": trigger_names.get(tid, "")}
                        for tid in tag.get("firingTriggerId") or []
                    ],
                })
        elif ttype == GA4_CONFIG_TAG:
            mid = params.get("measurementId")
            if isinstance(mid, str) and mid.strip().startswith("G-"):
                measurement_ids.add(mid.strip())
        elif ttype == UA_EVENT_TAG:
            cat = params.get("eventCategory") or ""
            act = params.get("eventAction") or ""
            lbl = params.get("eventLabel") or ""
            composed = "/".join(x for x in (cat, act, lbl) if x)
            if composed:
                ua_events.append({
                    "event_name": composed,
                    "tag_name": name,
                    "tag_id": str(tag.get("tagId")),
                    "paused": paused,
                })

    for trig in triggers:
        if trig.get("type") != CUSTOM_EVENT_TRIGGER:
            continue
        names = _collect_custom_event_names(trig)
        if names:
            custom_event_triggers.append({
                "trigger_name": trig.get("name") or f"trigger_{trig.get('triggerId')}",
                "trigger_id": str(trig.get("triggerId")),
                "event_name_candidates": names,
            })

    all_events = sorted({e["event_name"] for e in ga4_events})
    value_c = sorted(e for e in all_events if e in VALUE_EVENT_HINTS)
    conv_c = sorted(e for e in all_events
                    if e in CONVERSION_HINTS and e not in VALUE_EVENT_HINTS)
    builtin = sorted(e for e in all_events if e in ENGAGEMENT_OR_BUILTIN)
    review = sorted(e for e in all_events
                    if e not in VALUE_EVENT_HINTS
                    and e not in CONVERSION_HINTS
                    and e not in ENGAGEMENT_OR_BUILTIN)

    trigger_candidates = sorted({
        n for t in custom_event_triggers for n in t["event_name_candidates"]
    })

    return {
        "container": {
            "public_id": container.get("publicId") or "",
            "name": container.get("name") or "",
            "usage_context": container.get("usageContext") or [],
        },
        "container_version_id": cv.get("containerVersionId"),
        "export_time": export.get("exportTime") or "",
        "measurement_ids": sorted(measurement_ids),
        "ga4_event_tags": ga4_events,
        "ua_event_tags": ua_events,
        "custom_event_triggers": custom_event_triggers,
        "suggestions": {
            "value_event_candidates": value_c,
            "conversion_candidates": conv_c,
            "engagement_or_builtin": builtin,
            "review_needed": review,
            "custom_trigger_event_candidates": trigger_candidates,
        },
    }


def _yaml_quote(v) -> str:
    s = str(v)
    if s == "" or any(c in s for c in ':#{}[],&*?|>!%@`"\'') or s != s.strip():
        return '"' + s.replace('"', '\\"') + '"'
    return s


def render_draft(info: dict) -> str:
    """Render draft YAML thủ công để kiểm soát comment + thứ tự."""
    lines = [
        "# GA4 EVENT MAP - DRAFT tu dong tu GTM container export",
        "#",
        "# CAN THAN: day la file GOI Y, khong phai file ingest doc.",
        "# Buoc tiep theo:",
        "#   1. Review tung event trong discovered_events - xoa event rac/paused.",
        "#   2. Khai bao features + map 4 buoc funnel vao ga4_event_map.yaml",
        "#      (copy blocks tu file nay, dien steps.visits/engagements/...)",
        "#   3. Event names chi tin cay khi thay trong GTM export HOAC codebase",
        "#      (gtag('event' / dataLayer.push) - xem ONBOARDING.md Buoc 0.5).",
        "",
    ]

    doc = {
        "generated_by": "packs/web-analytics/ingest_gtm_export.py",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "container": info["container"],
        "container_version_id": info["container_version_id"],
        "export_time": info["export_time"],
        "measurement_ids": info["measurement_ids"],
        "discovered_events": {
            "ga4_event_tags": info["ga4_event_tags"],
            "ua_event_tags": info["ua_event_tags"],
            "custom_event_triggers": info["custom_event_triggers"],
        },
        "suggestions": info["suggestions"],
        "features": [],
    }

    dumped = yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=120)
    # yaml.safe_dump đã quote đúng; prepend header
    return "\n".join(lines) + dumped


def load_export_path(arg_path: str) -> Path:
    if arg_path:
        return Path(arg_path).expanduser()
    if CONFIG_PATH.is_file():
        cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
        p = ((cfg.get("data_sources") or {}).get("gtm") or {}).get("export_path")
        if p:
            return Path(str(p)).expanduser()
    return Path("")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="GTM container export -> draft ga4_event_map (không động DB)")
    parser.add_argument("export", nargs="?", default="",
                        help="Đường dẫn file container export JSON "
                             "(mặc định: gtm.export_path trong config.yaml)")
    parser.add_argument("--out", default=str(DEFAULT_OUT),
                        help="Đường dẫn file draft YAML đầu ra")
    args = parser.parse_args()

    path = load_export_path(args.export)
    if not str(path) or not path.is_file():
        print(f"[!] Không tìm thấy file export: {path or '(chưa cấu hình)'}")
        print("    Truyền trực tiếp: ingest_gtm_export.py <export.json>")
        print("    Hoặc điền data_sources.gtm.export_path trong config.yaml")
        return 1

    try:
        export = json.loads(path.read_text(encoding="utf-8-sig"))
    except (json.JSONDecodeError, OSError) as e:
        print(f"[!] Không đọc được export JSON: {e}")
        return 1

    cv = export.get("containerVersion")
    if not isinstance(cv, dict):
        print("[!] File không đúng format GTM container export "
              "(thiếu key 'containerVersion').")
        return 1

    info = discover(export)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_draft(info), encoding="utf-8")

    n_ga4 = len(info["ga4_event_tags"])
    n_trig = len({n for t in info["custom_event_triggers"]
                  for n in t["event_name_candidates"]})
    print(f"[+] Container: {info['container'].get('public_id') or '?'} "
          f"(v{info['container_version_id']}, export {info['export_time'] or '?'})")
    if info["measurement_ids"]:
        print(f"    Measurement IDs: {', '.join(info['measurement_ids'])}")
    print(f"    GA4 event tags : {n_ga4}")
    print(f"    UA event tags  : {len(info['ua_event_tags'])}")
    print(f"    Custom triggers: {len(info['custom_event_triggers'])} "
          f"({n_trig} event candidates)")
    sug = info["suggestions"]
    print(f"    Gợi ý value/conversion: {len(sug['value_event_candidates'])} / "
          f"{len(sug['conversion_candidates'])} events")
    print(f"[+] Draft đã ghi: {out_path}")
    print("    -> Review file draft, rồi map vào ga4_event_map.yaml.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
