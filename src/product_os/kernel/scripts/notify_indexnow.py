#!/usr/bin/env python3
"""
Gửi danh sách URL mới/vừa sửa lên IndexNow (api.indexnow.org).

IndexNow là giao thức ping miễn phí do Bing/Yandex khởi xướng - URL được
đẩy vào chỉ mục Bing nhanh hơn crawl thường, và các AI search engine dùng
chỉ mục Bing (Copilot, một số ChatGPT search) hưởng lợi trực tiếp.

Yêu cầu:
  - Host phải có file key tại {key_location} chứa đúng KEY (verify bắt buộc).
  - Tạo key 1 lần: chuỗi hex/uuid bất kỳ, đặt file <key>.txt ở web root.

Usage:
    ./.venv/bin/python scripts/notify_indexnow.py \
        --host example.com --key <INDEXNOW_KEY> \
        --urls "https://example.com/a,https://example.com/b"
    ./.venv/bin/python scripts/notify_indexnow.py --host example.com --key K \
        --url-file urls.txt --dry-run
    ./.venv/bin/python scripts/notify_indexnow.py --host example.com --key K \
        --from-scan            # lấy URL từ reports/web_scan.json
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from urllib.parse import urlparse
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT

INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow"
BATCH_LIMIT = 10_000


def _hostname(url_or_host: str) -> str:
    """Trả hostname lowercase đã parse - tránh bypass substring
    (vd example.com.attacker.com không được tính là example.com)."""
    s = url_or_host.strip().lower()
    if "://" not in s:
        s = "//" + s
    try:
        return (urlparse(s).hostname or "").lower()
    except ValueError:
        return ""

ROOT = WS_ROOT
SCAN_PATH = ROOT / "reports" / "web_scan.json"


def collect_urls(args) -> list[str]:
    urls: list[str] = []
    if args.urls:
        urls += [u.strip() for u in args.urls.split(",") if u.strip()]
    if args.url_file:
        p = Path(args.url_file).expanduser()
        if not p.is_file():
            print(f"[!] Không thấy file URL: {p}")
            sys.exit(1)
        urls += [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines()
                 if ln.strip() and not ln.startswith("#")]
    if args.from_scan:
        if not SCAN_PATH.is_file():
            print(f"[!] Không thấy {SCAN_PATH}. Chạy product-os scan trước.")
            sys.exit(1)
        try:
            scan = json.loads(SCAN_PATH.read_text(encoding="utf-8"))
            urls += [pg["url"] for pg in scan.get("pages", []) if pg.get("url")]
        except (OSError, ValueError, KeyError):
            print("[!] web_scan.json không đọc được danh sách pages.")
            sys.exit(1)
    # Dedup giữ thứ tự
    seen, out = set(), []
    for u in urls:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def submit_indexnow(host: str, key: str, key_location: str, url_list: list[str],
                    endpoint: str = INDEXNOW_ENDPOINT, timeout: float = 15.0) -> dict:
    """POST 1 batch <=10000 URL tới IndexNow. Trả {ok, status, detail}."""
    if not url_list:
        return {"ok": False, "status": 0, "detail": "url_list rỗng"}
    if len(url_list) > BATCH_LIMIT:
        return {"ok": False, "status": 0,
                "detail": f"Vượt {BATCH_LIMIT} URL/request - cần chia batch"}
    payload = {
        "host": host,
        "key": key,
        "keyLocation": key_location,
        "urlList": url_list,
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8",
                 "User-Agent": "ProductOS-IndexNow/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="ignore")[:300]
            return {"ok": resp.status in (200, 202), "status": resp.status,
                    "detail": body}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")[:300]
        return {"ok": False, "status": e.code, "detail": body}
    except Exception as e:  # noqa: BLE001 - network fail không được crash flow
        return {"ok": False, "status": 0, "detail": str(e)}


def main() -> int:
    p = argparse.ArgumentParser(description="Ping IndexNow với danh sách URL")
    p.add_argument("--host", required=True, help="Host không scheme, vd: example.com")
    p.add_argument("--key", required=True, help="IndexNow key (phải khớp file trên host)")
    p.add_argument("--key-location", default="",
                   help="URL file key, mặc định https://<host>/<key>.txt")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--urls", help="Danh sách URL phân cách dấu phẩy")
    src.add_argument("--url-file", help="File text, mỗi dòng 1 URL")
    src.add_argument("--from-scan", action="store_true",
                     help="Lấy toàn bộ URL từ reports/web_scan.json")
    p.add_argument("--dry-run", action="store_true", help="Chỉ in payload, không POST")
    p.add_argument("--endpoint", default=INDEXNOW_ENDPOINT)
    args = p.parse_args()

    host = args.host.strip().lower()
    key = args.key.strip()
    key_location = args.key_location.strip() or f"https://{host}/{key}.txt"

    urls = collect_urls(args)
    if not urls:
        print("[!] Không thu thập được URL nào.")
        return 1

    # IndexNow yêu cầu mọi URL cùng host - so hostname đã parse, không substring
    host_h = _hostname(host)
    foreign = [u for u in urls if _hostname(u) != host_h]
    if foreign:
        print(f"[!] {len(foreign)} URL không thuộc host {host}, loại bỏ:")
        for u in foreign[:5]:
            print(f"    - {u}")
        urls = [u for u in urls if u not in foreign]

    print(f"[*] {len(urls)} URL -> {host} (keyLocation={key_location})")
    if args.dry_run:
        print(json.dumps({"host": host, "key": key, "keyLocation": key_location,
                          "urlList": urls[:10], "_total": len(urls)},
                         ensure_ascii=False, indent=2))
        return 0

    batches = [urls[i:i + BATCH_LIMIT] for i in range(0, len(urls), BATCH_LIMIT)]
    ok_count = 0
    for i, batch in enumerate(batches, 1):
        res = submit_indexnow(host, key, key_location, batch,
                              endpoint=args.endpoint)
        status = "OK" if res["ok"] else "FAIL"
        print(f"  batch {i}/{len(batches)} ({len(batch)} URLs): {status} "
              f"HTTP {res['status']} {res['detail'][:120]}")
        if res["ok"]:
            ok_count += 1
    return 0 if ok_count == len(batches) else 1


if __name__ == "__main__":
    sys.exit(main())
