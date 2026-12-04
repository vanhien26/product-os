"""HTTP fetch + URL utilities cho website scan (read-only, public hosts only)."""

import ipaddress
import socket
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "ProductOSWebScan/1.0"
MAX_BYTES = 2_000_000
MAX_REDIRECT_HOPS = 5
# Phân nhóm theo 00_HARNESS_CORE/SEO_GEO_RESEARCH_SSOT.md mục 5:
# search bot quyết định visibility trong AI answers (Google/ChatGPT/Perplexity);
# training bot chỉ ảnh hưởng model training; user-fetch bots bỏ qua robots.txt.
AI_BOT_GROUPS = {
    "search": ("OAI-SearchBot", "Claude-SearchBot", "PerplexityBot"),
    "training": ("GPTBot", "ClaudeBot", "Google-Extended",
                 "Applebot-Extended", "CCBot", "Bytespider"),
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
