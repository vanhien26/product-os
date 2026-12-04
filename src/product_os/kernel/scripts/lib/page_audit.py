"""Phân tích 1 trang HTML: parse on-page signals + audit checks + schema E-E-A-T."""

import json
import re
import sys
import urllib.parse
from html.parser import HTMLParser
from pathlib import Path

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parent))
from web_fetch import follow_redirects  # noqa: E402

THIN_CONTENT_WORDS = 150
HEAVY_INLINE_BYTES = 50_000
SECURITY_HEADERS = {
    "strict-transport-security": "HSTS",
    "content-security-policy": "CSP",
    "x-content-type-options": "X-Content-Type-Options",
    "x-frame-options": "X-Frame-Options",
    "referrer-policy": "Referrer-Policy",
    "permissions-policy": "Permissions-Policy",
}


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
                self.charset = content.split("charset=", 1)[1].split(";", 1)[0].strip()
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
