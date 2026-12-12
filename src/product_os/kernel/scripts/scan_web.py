#!/usr/bin/env python3
"""Bounded, read-only technical audit of a public website after project intake.

Phạm vi: HTML/HTTP công khai - on-page SEO, technical SEO cơ bản, GEO readiness.
Không render JavaScript, không đo Core Web Vitals, không đăng nhập.

Logic lõi nằm trong scripts/lib/: web_fetch.py (HTTP/URL), page_audit.py
(HTML parse + checks). File này giữ orchestration scan + report + CLI.
"""

import argparse
import json
import re
import sys
import urllib.parse
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

try:
    import yaml
except ImportError:
    yaml = None

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
_s.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
from web_fetch import AI_BOT_GROUPS, USER_AGENT, fetch, normalize_url  # noqa: E402
from page_audit import audit_page, issue  # noqa: E402
ROOT = WS_ROOT


def sitemap_urls(sitemap_url, origin, fetcher):
    """Read one same-origin sitemap without following nested sitemap indexes."""
    try:
        sitemap_url = normalize_url(sitemap_url, origin)
        status, _, body = fetcher(sitemap_url)
        if status != 200:
            return []
        root = ET.fromstring(body)
        if not root.tag.endswith("urlset"):
            return []
        urls = []
        for node in root:
            if not node.tag.endswith("url"):
                continue
            loc = next((child.text for child in node if child.tag.endswith("loc")), None)
            if loc:
                try:
                    urls.append(normalize_url(loc, origin))
                except ValueError:
                    pass
            if len(urls) >= 500:
                break
        return urls
    except (OSError, ValueError, KeyError, ET.ParseError):
        return []


def geo_signals(start_url, fetcher=fetch):
    """GEO readiness: /llms.txt + AI crawler rules trong robots.txt."""
    parsed = urllib.parse.urlsplit(start_url)
    origin = (parsed.scheme, parsed.netloc, parsed.port)
    signals = {"llms_txt": None, "ai_bot_rules": {}}

    llms = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, "/llms.txt", "", ""))
    try:
        status, headers, body = fetcher(llms)
        signals["llms_txt"] = {"status": status,
                               "bytes": len(body) if status == 200 else 0}
    except (OSError, ValueError, KeyError):
        signals["llms_txt"] = {"status": None}

    robots_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, "/robots.txt", "", ""))
    try:
        status, _, body = fetcher(robots_url)
        if status == 200:
            text = body.decode("utf-8", errors="replace")
            for group, bots in AI_BOT_GROUPS.items():
                for bot in bots:
                    # tìm block User-agent: <bot> và xem có Disallow: / không
                    blocked = False
                    for m in re.finditer(rf"(?im)^user-agent:\s*{re.escape(bot)}\s*\n((?:[^\n]*\n)*?)(?=^user-agent:|\Z)", text):
                        if re.search(r"(?im)^disallow:\s*/\s*$", m.group(1)):
                            blocked = True
                    signals["ai_bot_rules"][bot] = {
                        "group": group,
                        "state": "blocked" if blocked else "allowed_or_unspecified"}
    except (OSError, ValueError, KeyError):
        pass
    return signals


def scan(start_url, max_pages=30, fetcher=fetch):
    start_url = normalize_url(start_url)
    parsed = urllib.parse.urlsplit(start_url)
    origin = (parsed.scheme, parsed.hostname, parsed.port)
    robots_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, "/robots.txt", "", ""))
    robots = RobotFileParser()
    robots.parse([])
    issues = []
    try:
        status, _, body = fetcher(robots_url)
        if status == 200:
            robots.parse(body.decode("utf-8", errors="replace").splitlines())
        elif status != 404:
            raise RuntimeError(f"robots.txt trả HTTP {status}")
    except (OSError, RuntimeError, ValueError) as exc:
        raise RuntimeError(f"Không kiểm tra được robots.txt: {exc}") from exc

    queue = deque([start_url])
    sitemap_seen = set()
    sitemap_candidates = robots.site_maps() or []
    sitemap_candidates.append(urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, "/sitemap.xml", "", "")))
    for sitemap in sitemap_candidates[:3]:
        for target in sitemap_urls(sitemap, origin, fetcher):
            sitemap_seen.add(target)
            if target not in queue and len(queue) < 500:
                queue.append(target)

    seen = set()
    pages = []
    link_graph = {}   # url -> set(targets)
    external_urls = set()
    meta_desc_map = {}
    while queue and len(seen) < max_pages:
        url = queue.popleft()
        if url in seen:
            continue
        if not robots.can_fetch(USER_AGENT, url):
            issues.append(issue("robots_blocked", url, "robots.txt chặn crawler",
                                "Xác nhận đây là chủ đích.", "review"))
            seen.add(url)
            pages.append({"url": url, "status": "robots_blocked"})
            continue
        seen.add(url)
        try:
            status, headers, body = fetcher(url)
            page_issues, internal, external, record = audit_page(url, status, headers, body)
            issues.extend(page_issues)
            pages.append(record)
            link_graph[url] = set(internal)
            external_urls.update(external)
            desc = record.get("meta_description", "").strip().casefold()
            if desc:
                meta_desc_map.setdefault(desc, []).append(url)
            if 300 <= status < 400:
                issues.append(issue("redirect", url, f"HTTP {status}; Location: {headers.get('location', '')}",
                                    "Kiểm tra đích chuyển hướng và cập nhật liên kết nội bộ tới URL đích.", "review"))
            for target in internal:
                try:
                    t = normalize_url(target, origin)
                except ValueError:
                    continue
                if t not in seen and t not in queue and len(queue) < 500:
                    queue.append(t)
        except (OSError, ValueError) as exc:
            pages.append({"url": url, "status": "fetch_error"})
            issues.append(issue("fetch_error", url, str(exc),
                                "Kiểm tra DNS, TLS và khả năng truy cập công khai.", "high"))

    # ---- post-processing ----
    titles = {}
    for page in pages:
        title = page.get("title", "").casefold()
        if title:
            titles.setdefault(title, []).append(page["url"])
    for urls in titles.values():
        if len(urls) > 1:
            for url in urls:
                issues.append(issue("duplicate_title", url,
                                    f"Title trùng với {len(urls) - 1} URL khác trong mẫu scan",
                                    "Kiểm tra intent từng trang; sửa title nếu các trang phục vụ mục đích khác nhau.", "review"))

    for desc, urls in meta_desc_map.items():
        if len(urls) > 1:
            for url in urls:
                issues.append(issue("duplicate_meta_description", url,
                                    f"Meta description trùng với {len(urls) - 1} URL khác trong mẫu scan",
                                    "Viết description riêng phản ánh nội dung từng trang.", "review"))

    # internal link graph: click depth từ start_url + orphan
    depth = {start_url: 0}
    frontier = deque([start_url])
    while frontier:
        cur = frontier.popleft()
        for nxt in link_graph.get(cur, ()):
            try:
                nxt_n = normalize_url(nxt, origin)
            except ValueError:
                continue
            if nxt_n not in depth:
                depth[nxt_n] = depth[cur] + 1
                frontier.append(nxt_n)
    max_depth = max(depth.values()) if depth else 0
    for page in pages:
        url = page["url"]
        if url in sitemap_seen and url != start_url and url not in depth and page.get("status") == 200:
            issues.append(issue("orphan_page", url,
                                "Có trong sitemap nhưng không có đường link nội bộ từ trang bắt đầu trong mẫu scan",
                                "Kiểm tra điều hướng/internal links toàn site - trang mồ côi khó được crawl và rank.", "high"))
        d = depth.get(url)
        if d is not None and d >= 4:
            issues.append(issue("deep_page", url, f"Cách trang chủ {d} click trong đồ thị link nội bộ",
                                "Trang quan trọng nên trong vòng 3 click từ trang chủ; xem lại cấu trúc điều hướng.", "review"))

    # GEO signals
    try:
        geo = geo_signals(start_url, fetcher)
    except (OSError, ValueError):
        geo = {"llms_txt": None, "ai_bot_rules": {}}
    if geo.get("llms_txt") and geo["llms_txt"].get("status") != 200:
        issues.append(issue("missing_llms_txt", start_url,
                            f"/llms.txt trả HTTP {geo['llms_txt'].get('status')}",
                            "llms.txt là gợi ý (không bắt buộc) giúp AI crawler hiểu site - cân nhắc thêm nếu định hướng GEO.", "low"))
    for bot, info in (geo.get("ai_bot_rules") or {}).items():
        if isinstance(info, dict) and info.get("state") == "blocked":
            group = info.get("group", "")
            if group == "search":
                issues.append(issue("ai_bot_blocked", start_url,
                                    f"robots.txt chặn AI search bot {bot}",
                                    "Search bot bị chặn = mất khả năng xuất hiện trong AI answers của engine đó. Xác nhận chủ đích trước khi giữ.", "high"))
            else:
                issues.append(issue("ai_bot_blocked", start_url,
                                    f"robots.txt chặn AI training bot {bot}",
                                    "Training bot bị chặn chỉ ảnh hưởng model training, không ảnh hưởng AI search visibility. Nên ghi decision log nếu là chủ đích.", "review"))

    return {"website_url": start_url, "scanned_at": datetime.now(timezone.utc).isoformat(),
            "pages_scanned": len(seen), "max_pages": max_pages,
            "remaining_urls": len(queue), "sitemap_urls_seen": len(sitemap_seen),
            "max_click_depth": max_depth,
            "external_links_found": len(external_urls),
            "geo": geo,
            "pages": pages, "issues": issues,
            "scope": "HTML và HTTP công khai; không đo Core Web Vitals, JavaScript, đăng nhập hoặc dữ liệu GA4/GSC"}


def diff_scans(prev, curr):
    if not isinstance(prev, dict) or not isinstance(curr, dict):
        return None
    prev_url = prev.get("website_url")
    if not prev_url or prev_url != curr.get("website_url"):
        return None
    prev_keys = {(i.get("code"), i.get("url")): i for i in prev.get("issues", [])}
    curr_keys = {(i.get("code"), i.get("url")): i for i in curr.get("issues", [])}
    new_issues = [curr_keys[k] for k in curr_keys if k not in prev_keys]
    resolved_issues = [prev_keys[k] for k in prev_keys if k not in curr_keys]
    return {
        "prev_scanned_at": prev.get("scanned_at"),
        "pages_delta": curr.get("pages_scanned", 0) - prev.get("pages_scanned", 0),
        "new_issues": new_issues,
        "resolved_issues": resolved_issues,
    }


def markdown_report(result, diff=None):
    lines = ["# Báo cáo technical audit website", "", f"- Website: {result['website_url']}",
             f"- Thời điểm UTC: {result['scanned_at']}",
             f"- Trang đã quét: {result['pages_scanned']}/{result['max_pages']}",
             f"- URL còn chờ: {result['remaining_urls']}",
             f"- Click depth tối đa: {result.get('max_click_depth', '-')}",
             f"- Link ngoài phát hiện: {result.get('external_links_found', 0)}",
             f"- Phạm vi: {result['scope']}", "",
             "## Review SEO/GEO tiếp theo", "",
             "Đối chiếu các phát hiện với `packs/web-analytics/seo_geo_review.md`.",
             "Cần dữ liệu GSC/GA4 và review nội dung để xác định intent, tác động chuyển đổi và mức ưu tiên sửa.",
             "JSON-LD hợp lệ không bảo đảm rich result hoặc AI citation.", ""]
    if diff:
        lines += [
            "## Biến động so với lần quét trước", "",
            f"- Lần quét trước (UTC): {diff.get('prev_scanned_at') or '-'}",
            f"- Chênh lệch số trang quét: {diff['pages_delta']:+d}",
            f"- Lỗi mới phát sinh: {len(diff['new_issues'])}",
            f"- Lỗi đã khắc phục: {len(diff['resolved_issues'])}", "",
        ]
        for i in diff["new_issues"][:10]:
            lines.append(f"  - [MỚI] `{i['code']}` tại {i['url']}")
        for i in diff["resolved_issues"][:10]:
            lines.append(f"  - [ĐÃ XỬ LÝ] `{i['code']}` tại {i['url']}")
        if diff["new_issues"] or diff["resolved_issues"]:
            lines.append("")
    lines += ["## GEO signals", ""]
    geo = result.get("geo") or {}
    llms = geo.get("llms_txt") or {}
    lines.append(f"- `/llms.txt`: HTTP {llms.get('status', 'không kiểm tra được')}")
    for bot, info in (geo.get("ai_bot_rules") or {}).items():
        if isinstance(info, dict):
            lines.append(f"- AI crawler `{bot}` ({info.get('group', '?')}): {info.get('state')}")
        else:
            lines.append(f"- AI crawler `{bot}`: {info}")
    lines += ["", "## Phát hiện", ""]
    if not result["issues"]:
        lines.append("Không thấy lỗi trong phạm vi đã quét.")
    for i in result["issues"]:
        lines += [f"### {i['code']} - {i['url']}", "", f"- Mức độ: {i['severity']}",
                  f"- Bằng chứng: {i['evidence']}", f"- Hướng sửa: {i['suggested_fix']}", ""]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Technical audit HTML/HTTP công khai của website")
    parser.add_argument("--url", help="URL website; mặc định đọc project.website_url từ config.yaml")
    parser.add_argument("--max-pages", type=int, default=30, help="Số trang tối đa, mặc định 30")
    args = parser.parse_args()
    if not 1 <= args.max_pages <= 100:
        parser.error("--max-pages phải trong khoảng 1-100")
    url = args.url
    if not url and yaml:
        config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
        _proj = config.get("project") or {}
        if not isinstance(_proj, dict):
            _proj = {"name": str(_proj)}
        url = _proj.get("website_url")
    if not url or "{{" in url:
        parser.error("Chưa có project.website_url; truyền --url hoặc hoàn tất intake")
    try:
        result = scan(url, args.max_pages)
    except (ValueError, RuntimeError) as exc:
        print(f"[!] Scan thất bại: {exc}", file=sys.stderr)
        return 1
    output = ROOT / "reports"
    output.mkdir(exist_ok=True)
    scan_json_path = output / "web_scan.json"
    prev_data = None
    if scan_json_path.is_file():
        try:
            prev_data = json.loads(scan_json_path.read_text(encoding="utf-8"))
            (output / "web_scan_prev.json").write_text(
                json.dumps(prev_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        except Exception:
            prev_data = None
    diff = diff_scans(prev_data, result)
    scan_json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "web_scan.md").write_text(markdown_report(result, diff=diff), encoding="utf-8")
    from build_web_review import build_review, gsc_by_page
    gsc, gap = gsc_by_page()
    (output / "web_review.md").write_text(build_review(result, gsc, gap), encoding="utf-8")
    print(f"[+] Đã quét {result['pages_scanned']} trang, ghi nhận {len(result['issues'])} phát hiện")
    print(f"    -> {output / 'web_scan.md'}")
    print(f"    -> {output / 'web_review.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
