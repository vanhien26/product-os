#!/usr/bin/env python3
"""Bounded, read-only technical audit of a public website after project intake.

Phạm vi: HTML/HTTP công khai - on-page SEO, technical SEO cơ bản, GEO readiness.
Không render JavaScript, không đo Core Web Vitals, không đăng nhập.
"""

import argparse
import ipaddress
import json
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

try:
    import yaml
except ImportError:
    yaml = None

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
ROOT = WS_ROOT
USER_AGENT = "ProductOSWebScan/1.0"
MAX_BYTES = 2_000_000
THIN_CONTENT_WORDS = 150
HEAVY_INLINE_BYTES = 50_000
MAX_REDIRECT_HOPS = 5
# Phân nhóm theo 00_HARNESS_CORE/SEO_GEO_RESEARCH_SSOT.md mục 5:
# search bot quyết định visibility trong AI answers (Google/ChatGPT/Perplexity);
# training bot chỉ ảnh hưởng model training; user-fetch bots bỏ qua robots.txt.
AI_BOT_GROUPS = {
    "search": ("OAI-SearchBot", "Claude-SearchBot", "PerplexityBot"),
    "training": ("GPTBot", "ClaudeBot", "Google-Extended",
                 "Applebot-Extended", "CCBot", "Bytespider"),
}
SECURITY_HEADERS = {
    "strict-transport-security": "HSTS",
    "content-security-policy": "CSP",
    "x-content-type-options": "X-Content-Type-Options",
    "x-frame-options": "X-Frame-Options",
    "referrer-policy": "Referrer-Policy",
    "permissions-policy": "Permissions-Policy",
}


def normalize_url(url, origin=None):
    parsed = urllib.parse.urlsplit(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL phải dùng http hoặc https và có hostname")
    if parsed.username or parsed.password:
        raise ValueError("URL không được chứa thông tin đăng nhập")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Port không hợp lệ") from exc
    host = parsed.hostname.lower()
    if origin and (parsed.scheme, host, port) != origin:
        raise ValueError("URL ngoài website đang scan")
    path = parsed.path or "/"
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc.lower(), path, parsed.query, ""))


def public_host(url):
    parsed = urllib.parse.urlsplit(url)
    addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise ValueError("Website phải trỏ tới địa chỉ IP công khai")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def fetch(url):
    public_host(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xml,text/plain"})
    try:
        response = OPENER.open(req, timeout=10)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        return response.status, {k.lower(): v for k, v in response.headers.items()}, response.read(MAX_BYTES + 1)[:MAX_BYTES]


def follow_redirects(url, fetcher=fetch, max_hops=MAX_REDIRECT_HOPS):
    """Đếm chuỗi redirect. Trả (hops, final_status, loop)."""
    seen = {url}
    hops = 0
    cur = url
    while hops < max_hops:
        try:
            status, headers, _ = fetcher(cur)
        except (OSError, ValueError):
            return hops, None, False
        if not (300 <= status < 400):
            return hops, status, False
        loc = headers.get("location", "")
        if not loc:
            return hops, status, False
        nxt = urllib.parse.urljoin(cur, loc)
        if nxt in seen:
            return hops, status, True
        seen.add(nxt)
        cur = nxt
        hops += 1
    return hops, None, False


class PageParser(HTMLParser):
    WORD_TAGS_SKIP = {"script", "style", "noscript", "template", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.meta_description = ""
        self.robots_meta = ""
        self.h1_count = 0
        self.h1 = []
        self.h2 = []
        self.canonical = ""
        self.noindex = False
        self.lang = ""
        self.charset = ""
        self.viewport = False
        self.og = {}
        self.hreflang = []
        self.favicon = False
        self.links = []
        self.external_links = []
        self.empty_anchors = 0
        self.images_missing_alt = 0
        self.ids = set()
        self.duplicate_ids = 0
        self.in_title = False
        self.in_heading = None
        self.in_jsonld = False
        self.jsonld_text = ""
        self.jsonld_blocks = 0
        self.invalid_jsonld = 0
        self.jsonld_objects = []
        self.word_count = 0
        self._word_buf = []
        self._skip_depth = 0
        self._in_anchor = False
        self._anchor_has_text = False
        self.render_blocking_scripts = 0
        self.async_defer_scripts = 0
        self.stylesheet_count = 0
        self.inline_script_bytes = 0
        self.inline_style_bytes = 0
        self._in_inline_script = False
        self._in_inline_style = False
        self._script_src = ""
        self._script_async = False
        self._script_defer = False

    # ---- helpers ----
    def _flush_words(self):
        text = " ".join(self._word_buf)
        self.word_count += len(re.findall(r"\w+", text, flags=re.UNICODE))
        self._word_buf = []

    # ---- tags ----
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        tag = tag.lower()
        if tag in self.WORD_TAGS_SKIP:
            self._skip_depth += 1
        if tag == "html":
            self.lang = (a.get("lang") or "").strip()
        elif tag == "head":
            pass
        elif tag == "title":
            self.in_title = True
        elif tag == "meta":
            key = (a.get("name") or "").lower()
            prop = (a.get("property") or "").lower()
            content = (a.get("content") or "").strip()
            http_equiv = (a.get("http-equiv") or "").lower()
            if a.get("charset"):
                self.charset = a["charset"].strip()
            if key == "description":
                self.meta_description = content
            elif key == "robots":
                self.robots_meta = content
                if "noindex" in content.lower():
                    self.noindex = True
            elif key == "viewport":
                self.viewport = True
            elif http_equiv == "content-type" and "charset=" in content.lower():
                self.charset = content.split("charset=", 1)[1].split(";")[0].strip()
            elif prop.startswith("og:"):
                self.og[prop] = content
        elif tag == "link":
            rel = (a.get("rel") or "").lower().split()
            href = (a.get("href") or "").strip()
            if "canonical" in rel:
                self.canonical = href
            if "icon" in rel or "shortcut icon" in rel:
                self.favicon = True
            if "alternate" in rel and a.get("hreflang"):
                self.hreflang.append({"lang": a.get("hreflang"), "href": href})
            if "stylesheet" in rel:
                self.stylesheet_count += 1
        elif tag == "h1":
            self.h1_count += 1
            self.in_heading = "h1"
            self.h1.append("")
        elif tag == "h2":
            self.in_heading = "h2"
            self.h2.append("")
        elif tag == "a":
            href = a.get("href") or ""
            if href:
                self.links.append(href)
            self._in_anchor = True
            self._anchor_has_text = False
        elif tag == "img" and "alt" not in a:
            self.images_missing_alt += 1
        elif tag == "script":
            src = (a.get("src") or "").strip()
            self._script_src = src
            self._script_async = "async" in a
            self._script_defer = "defer" in a
            self._in_inline_script = not src
            if src and not (self._script_async or self._script_defer):
                self.render_blocking_scripts += 1
            elif src:
                self.async_defer_scripts += 1
            if a.get("type", "").lower() == "application/ld+json":
                self.in_jsonld = True
                self.jsonld_text = ""
                self.jsonld_blocks += 1
        elif tag == "style":
            self._in_inline_style = True

    def handle_startendtag(self, tag, attrs):
        # self-closing: xử lý tối thiểu (img, meta, link đã xử lý ở trên qua starttag)
        self.handle_starttag(tag, attrs)
        if tag.lower() in self.WORD_TAGS_SKIP:
            self._skip_depth = max(0, self._skip_depth - 1)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self.WORD_TAGS_SKIP and self._skip_depth > 0:
            self._skip_depth -= 1
        if tag == "title":
            self.in_title = False
        elif tag == "script":
            if self.in_jsonld:
                try:
                    parsed_ld = json.loads(self.jsonld_text)
                    self.jsonld_objects.append(parsed_ld)
                except json.JSONDecodeError:
                    self.invalid_jsonld += 1
                self.in_jsonld = False
            self._in_inline_script = False
            self._script_src = ""
            self._script_async = self._script_defer = False
        elif tag == "style":
            self._in_inline_style = False
        elif tag == self.in_heading:
            self.in_heading = None
        elif tag == "a" and self._in_anchor:
            if not self._anchor_has_text:
                self.empty_anchors += 1
            self._in_anchor = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.in_heading == "h1" and self.h1:
            self.h1[-1] += data
        elif self.in_heading == "h2" and self.h2:
            self.h2[-1] += data
        if self.in_jsonld:
            self.jsonld_text += data
        if self._in_anchor and data.strip():
            self._anchor_has_text = True
        if self._in_inline_script:
            self.inline_script_bytes += len(data.encode("utf-8", errors="ignore"))
        elif self._in_inline_style:
            self.inline_style_bytes += len(data.encode("utf-8", errors="ignore"))
        if self._skip_depth == 0 and not self.in_jsonld:
            self._word_buf.append(data)


def _flatten_jsonld_items(objects):
    items = []
    for obj in objects:
        if isinstance(obj, list):
            items.extend(x for x in obj if isinstance(x, dict))
        elif isinstance(obj, dict):
            if isinstance(obj.get("@graph"), list):
                items.extend(x for x in obj["@graph"] if isinstance(x, dict))
            else:
                items.append(obj)
    return items


def check_schema_eeat(jsonld_objects, url):
    """Kiểm tra độ đầy đủ thuộc tính E-E-A-T / GEO của Schema.org JSON-LD."""
    items = _flatten_jsonld_items(jsonld_objects)
    types = []
    findings = []
    for item in items:
        raw_t = item.get("@type")
        t_list = raw_t if isinstance(raw_t, list) else ([raw_t] if raw_t else [])
        for t in t_list:
            if t not in types:
                types.append(t)
        t_set = set(t_list)
        if t_set & {"Article", "BlogPosting", "NewsArticle"}:
            missing = [k for k in ("author", "datePublished") if not item.get(k)]
            if not (item.get("dateModified") or item.get("datePublished")):
                missing.append("dateModified")
            if missing:
                findings.append(issue(
                    "incomplete_schema_article", url,
                    f"Schema Article thiếu: {', '.join(dict.fromkeys(missing))}",
                    "Bổ sung author và datePublished/dateModified để tăng tín hiệu E-E-A-T cho Search & AI.",
                    "low",
                ))
        if "Product" in t_set:
            missing = [k for k in ("name", "offers") if not item.get(k)]
            if missing:
                findings.append(issue(
                    "incomplete_schema_product", url,
                    f"Schema Product thiếu: {', '.join(missing)}",
                    "Bổ sung name và offers (giá, tình trạng hàng) cho rich results & AI shopping.",
                    "medium",
                ))
        if t_set & {"Organization", "LocalBusiness"}:
            if not item.get("sameAs"):
                findings.append(issue(
                    "incomplete_schema_org", url,
                    "Schema Organization thiếu sameAs",
                    "Thêm sameAs liên kết hồ sơ mạng xã hội/Wikipedia chính thức để AI xác thực thực thể.",
                    "low",
                ))
        if "FAQPage" in t_set and not item.get("mainEntity"):
            findings.append(issue(
                "incomplete_schema_faq", url,
                "Schema FAQPage thiếu mainEntity",
                "Thêm danh sách Question/Answer vào mainEntity.",
                "low",
            ))
    return types, findings


def issue(code, url, evidence, fix, severity="medium"):
    return {"code": code, "url": url, "severity": severity,
            "evidence": evidence, "suggested_fix": fix}


def audit_page(url, status, headers, body):
    headers = {key.lower(): value for key, value in headers.items()}
    findings = []
    record = {"url": url, "status": status, "content_type": "", "title": "",
              "meta_description": "", "h1": [], "h2": [], "canonical": "",
              "noindex": False, "lang": "", "word_count": 0,
              "jsonld_blocks": 0, "internal_links": 0, "external_links": 0}
    if status >= 400:
        findings.append(issue("http_error", url, f"HTTP {status}",
                              "Sửa URL hoặc khôi phục trang; cập nhật liên kết trỏ tới trang.", "high"))
        return findings, [], [], record
    content_type = headers.get("content-type", "")
    record["content_type"] = content_type
    if "text/html" not in content_type.lower():
        return findings, [], [], record

    page = PageParser()
    if "charset=" in content_type.lower():
        page.charset = content_type.lower().split("charset=", 1)[1].split(";", 1)[0].strip()
    page.feed(body.decode("utf-8", errors="replace"))
    page._flush_words()

    # duplicate id check
    # (ids thu thập qua attribute - HTMLParser không expose trực tiếp, đếm lại nhanh)
    ids = re.findall(r'\bid=["\']([^"\']+)["\']', body.decode("utf-8", errors="replace"))
    dup_ids = len(ids) - len(set(ids))

    record.update({
        "title": page.title.strip(), "meta_description": page.meta_description,
        "h1": [h.strip() for h in page.h1], "h2": [h.strip() for h in page.h2],
        "canonical": page.canonical, "noindex": page.noindex, "lang": page.lang,
        "word_count": page.word_count, "jsonld_blocks": page.jsonld_blocks,
        "internal_links": len(page.links),
    })

    same_origin = urllib.parse.urlsplit(url)
    internal, external = [], []
    for href in page.links:
        try:
            absu = urllib.parse.urljoin(url, href)
            p = urllib.parse.urlsplit(absu)
            if p.scheme in ("http", "https") and p.netloc.lower() == same_origin.netloc.lower():
                internal.append(absu)
            elif p.scheme in ("http", "https"):
                external.append(absu)
        except ValueError:
            pass
    record["external_links"] = len(set(external))

    checks = (
        (not page.title.strip(), "missing_title", "Không có thẻ title", "Thêm title mô tả rõ nội dung trang."),
        (not page.meta_description, "missing_description", "Không có meta description", "Thêm mô tả riêng cho trang."),
        (page.h1_count == 0, "missing_h1", "Không có H1", "Thêm H1 mô tả nội dung chính."),
        (page.h1_count > 1, "multiple_h1", f"Có {page.h1_count} H1", "Xem lại cấu trúc heading chính."),
        (not page.lang, "missing_lang", "Thẻ html không có lang", "Khai báo ngôn ngữ trang trong thẻ html."),
        (not page.charset, "missing_charset", "Không khai báo charset (meta charset hoặc header)", "Thêm <meta charset=\"utf-8\"> trong head."),
        (not page.viewport, "missing_viewport", "Không có meta viewport", "Thêm <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"> cho mobile."),
        (page.images_missing_alt > 0, "missing_image_alt", f"{page.images_missing_alt} ảnh không có alt", "Thêm alt phù hợp cho ảnh có nội dung."),
        (page.empty_anchors > 0, "empty_anchor", f"{page.empty_anchors} link không có anchor text", "Thêm text mô tả đích đến cho link (tránh 'click here')."),
        (page.word_count < THIN_CONTENT_WORDS, "thin_content", f"Chỉ ~{page.word_count} từ nội bản", "Kiểm tra trang có đủ nội dung trả lời intent không; có thể là template rỗng."),
        (not page.favicon, "missing_favicon", "Không có favicon", "Thêm link rel=icon."),
        (dup_ids > 0, "duplicate_id", f"{dup_ids} thuộc tính id bị trùng", "ID phải duy nhất trong trang - trùng id làm hỏng anchor, label và JS."),
        (page.render_blocking_scripts > 0, "render_blocking_script", f"{page.render_blocking_scripts} script chặn render (src, không async/defer)", "Thêm async/defer cho script không cần chặn first paint, hoặc defer."),
        (page.inline_script_bytes > HEAVY_INLINE_BYTES, "heavy_inline_script", f"Inline script ~{page.inline_script_bytes//1024}KB", "Cân nhắc tách ra file ngoài để cache được."),
        (page.inline_style_bytes > HEAVY_INLINE_BYTES, "heavy_inline_style", f"Inline style ~{page.inline_style_bytes//1024}KB", "Cân nhắc tách ra file CSS ngoài để cache được."),
        (page.stylesheet_count > 4, "many_stylesheets", f"{page.stylesheet_count} stylesheet", "Gộp CSS hoặc dùng critical CSS - nhiều request chặn render."),
    )
    for triggered, code, evidence, fix in checks:
        if triggered:
            sev = "high" if code in ("missing_title", "missing_h1", "http_error") else "medium"
            findings.append(issue(code, url, evidence, fix, sev))

    if page.noindex or "noindex" in page.robots_meta.lower():
        findings.append(issue("noindex", url, f"meta robots: {page.robots_meta or 'noindex'}",
                              "Xác nhận trang có chủ đích không được index; gỡ noindex nếu cần xuất hiện trên tìm kiếm.", "review"))
    x_robots = headers.get("x-robots-tag", "")
    if "noindex" in x_robots.lower():
        findings.append(issue("x_robots_noindex", url, f"X-Robots-Tag: {x_robots}",
                              "Xác nhận chủ đích chặn index ở HTTP header.", "review"))
    if page.invalid_jsonld:
        findings.append(issue("invalid_jsonld", url, f"{page.invalid_jsonld} khối JSON-LD không parse được",
                              "Sửa cú pháp JSON-LD, rồi kiểm tra loại schema và nội dung hiển thị.", "medium"))
    schema_types, schema_findings = check_schema_eeat(page.jsonld_objects, url)
    record["schema_types"] = schema_types
    findings.extend(schema_findings)
    if not page.canonical:
        findings.append(issue("missing_canonical", url, "Không có rel=canonical",
                              "Xác nhận URL chuẩn và thêm canonical nếu có nguy cơ nội dung trùng lặp.", "review"))
    if 300 <= status < 400:
        loc = headers.get("location", "")
        hops, final_status, loop = follow_redirects(url)
        if loop:
            findings.append(issue("redirect_loop", url, f"Redirect quay vòng sau {hops} hop",
                                  "Sửa chuỗi redirect - loop làm crawl budget lãng phí và UX hỏng.", "high"))
        elif hops > 1:
            findings.append(issue("redirect_chain", url, f"Chuỗi {hops} hop -> HTTP {final_status}",
                                  "Rút gọn redirect về 1 hop tới URL đích.", "medium"))
        findings.append(issue("redirect", url, f"HTTP {status}; Location: {loc}",
                              "Kiểm tra đích chuyển hướng và cập nhật liên kết nội bộ tới URL đích.", "review"))

    missing_sec = [name for header, name in SECURITY_HEADERS.items() if header not in headers]
    if missing_sec:
        findings.append(issue("missing_security_headers", url,
                              f"Thiếu header: {', '.join(missing_sec)}",
                              "Cân nhắc thêm security headers (HSTS, CSP, X-Content-Type-Options...) ở tầng server/CDN.", "low"))

    return findings, internal, external, record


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
    anchor_map = {}   # url -> set(anchor texts rỗng?) - đơn giản: url -> list empty anchor count đã trong record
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
        url = (config.get("project") or {}).get("website_url")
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
