#!/usr/bin/env python3
"""Regenerate the synthetic first-scan example without network access."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from build_web_review import build_review
from scan_web import markdown_report, scan


def html(head: str, body: str) -> bytes:
    return (f'<html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'{head}</head><body>{body}</body></html>').encode("utf-8")


PAGES = {
    "https://example.test/robots.txt": (200, {"content-type": "text/plain"},
                                        b"User-agent: *\nAllow: /\n"),
    "https://example.test/llms.txt": (404, {"content-type": "text/plain"}, b""),
    "https://example.test/sitemap.xml": (200, {"content-type": "application/xml"},
        b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        b'<url><loc>https://example.test/</loc></url>'
        b'<url><loc>https://example.test/pricing</loc></url>'
        b'</urlset>'),
    "https://example.test/": (200, {"content-type": "text/html"}, html(
        '<title>Example Store</title><meta name="description" content="Example Store plans">'
        '<link rel="canonical" href="https://example.test/">',
        '<h1>Choose a plan</h1><p>Compare plans before you buy.</p>'
        '<a href="/pricing">View pricing</a><a href="/retired">Old offer</a>')),
    "https://example.test/pricing": (200, {"content-type": "text/html",
                                          "x-robots-tag": "noindex"}, html(
        '<title>Plans and prices</title><meta name="description" content="Compare our plans">'
        '<link rel="canonical" href="https://example.test/pricing">',
        '<h1>Plans and prices</h1><p>Compare the available plans.</p>')),
    "https://example.test/retired": (404, {"content-type": "text/html"}, b"Not found"),
}


def fetch(url: str):
    return PAGES[url]


def main() -> int:
    result = scan("https://example.test/", max_pages=10, fetcher=fetch)
    result["scanned_at"] = "2026-11-29T00:00:00+00:00"
    prefix = ("# SYNTHETIC EXAMPLE\n\n"
              "This report uses a fictional website and generated HTML. "
              "It is not a scan of a real business.\n\n")
    directory = Path(__file__).resolve().parent
    (directory / "web_scan.md").write_text(
        (prefix + markdown_report(result)).rstrip() + "\n", encoding="utf-8")
    (directory / "web_review.md").write_text(
        (prefix + build_review(result, gsc_gap="No GSC data connected",
                               citation_gap="No AI citation data connected")).rstrip() + "\n",
        encoding="utf-8")
    print(f"Generated sample reports in {directory}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
