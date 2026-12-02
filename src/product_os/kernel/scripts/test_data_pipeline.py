#!/usr/bin/env python3
"""Regression test cho data pipeline (không gọi API, không ghi DB).

Chạy:
    ./.venv/bin/python scripts/test_data_pipeline.py
"""

import importlib.util
import csv
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import sys as _s; _s.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _ws import WS_ROOT
ROOT = WS_ROOT
PACK_DIR = ROOT / "packs" / "web-analytics"
sys.path.insert(0, str(PACK_DIR))
sys.path.insert(0, str(ROOT / "src"))


def load_module(name: str, relative_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ga4 = load_module("ingest_ga4_api", "packs/web-analytics/ingest_ga4_api.py")
gsc = load_module("ingest_gsc_api", "packs/web-analytics/ingest_gsc_api.py")
gsc_csv = load_module("ingest_gsc_csv", "packs/web-analytics/ingest_gsc_csv.py")
decisions = load_module("track_decisions", "scripts/track_decisions.py")
query = load_module("query_analytics", "scripts/query_analytics.py")
dashboard = load_module("build_dashboard", "scripts/build_dashboard.py")
web_scan = load_module("scan_web", "scripts/scan_web.py")
web_review = load_module("build_web_review", "scripts/build_web_review.py")
ai_citations = load_module("ingest_ai_citations_csv", "packs/web-analytics/ingest_ai_citations_csv.py")
from _ingest_common import mark_source_real
from product_os.workspace import find_workspace


def scoped_feature(feature_id: str):
    return {
        "feature_id": feature_id,
        "steps": {
            "visits": {
                "kind": "metric",
                "value": "sessions",
                "filter": {
                    "dimension": "pagePath",
                    "value": f"/{feature_id}",
                    "match": "contains",
                },
            },
            "conversions": {"kind": "event", "value": "sign_up"},
        },
    }


class TestGscCtr(unittest.TestCase):
    def test_fraction_to_percent(self):
        self.assertAlmostEqual(gsc_csv.norm_ctr("0.0234"), 2.34)
        self.assertAlmostEqual(gsc.normalize_ctr(0.0234), 2.34)

    def test_percent_suffix(self):
        self.assertAlmostEqual(gsc_csv.norm_ctr("2.34%"), 2.34)

    def test_percent_number(self):
        self.assertAlmostEqual(gsc_csv.norm_ctr("2.34"), 2.34)
        self.assertAlmostEqual(gsc.normalize_ctr(2.34), 2.34)


class TestGscChunks(unittest.TestCase):
    def test_month_boundaries(self):
        chunks = list(gsc.month_chunks(date(2026, 1, 15), date(2026, 3, 2)))
        self.assertEqual(chunks[0], (date(2026, 1, 15), date(2026, 1, 31)))
        self.assertEqual(chunks[1], (date(2026, 2, 1), date(2026, 2, 28)))
        self.assertEqual(chunks[2], (date(2026, 3, 1), date(2026, 3, 2)))


class TestGa4Validation(unittest.TestCase):
    def test_scoped_metric_accepted(self):
        features = ga4.validate_features(
            [scoped_feature("pricing"), scoped_feature("onboarding")],
            "purchaseRevenue")
        self.assertEqual(len(features), 2)
        self.assertEqual(features[0]["steps"][0]["filters"][0]["dimension"], "pagePath")

    def test_unscoped_metric_rejected_when_multiple_features(self):
        bad = scoped_feature("pricing")
        bad["steps"]["visits"].pop("filter")
        with self.assertRaises(ValueError):
            ga4.validate_features([bad, scoped_feature("onboarding")], "purchaseRevenue")

    def test_unscoped_metric_allowed_for_single_feature(self):
        single = scoped_feature("pricing")
        single["steps"]["visits"].pop("filter")
        features = ga4.validate_features([single], "purchaseRevenue")
        self.assertEqual(len(features), 1)

    def test_revenue_true_uses_value_event_scope(self):
        feature = scoped_feature("pricing")
        feature["revenue"] = True
        feature["steps"]["value_events"] = {"kind": "event", "value": "purchase"}
        normalized = ga4.validate_features([feature], "purchaseRevenue")[0]
        self.assertEqual(normalized["revenue"]["metric"], "purchaseRevenue")
        self.assertEqual(normalized["revenue"]["filters"][0]["value"], "purchase")

    def test_duplicate_revenue_scope_rejected(self):
        first = scoped_feature("pricing")
        first["revenue"] = {"event": "purchase"}
        second = scoped_feature("onboarding")
        second["revenue"] = {"event": "purchase"}
        with self.assertRaises(ValueError):
            ga4.validate_features([first, second], "purchaseRevenue")


class TestDecisionDirection(unittest.TestCase):
    def test_higher_is_better(self):
        self.assertTrue(decisions.is_achieved(12, 10, "higher"))
        self.assertFalse(decisions.is_achieved(9, 10, "higher"))

    def test_lower_is_better(self):
        self.assertTrue(decisions.is_achieved(8, 10, "lower"))
        self.assertFalse(decisions.is_achieved(11, 10, "lower"))


class TestQueryFormatting(unittest.TestCase):
    def test_none_safe(self):
        self.assertEqual(query.fmt_int(None), "0")
        self.assertEqual(query.fmt_pct(None), "N/A")


class TestWorkspaceAndSearch(unittest.TestCase):
    def test_missing_workspace_returns_none(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"PRODUCT_OS_ROOT": ""}):
                with patch("pathlib.Path.cwd", return_value=Path(directory)):
                    self.assertIsNone(find_workspace())

    def test_search_aggregation_weights_impressions(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "analytics.sqlite"
            conn = sqlite3.connect(db)
            conn.executescript((ROOT / "07_ANALYTICS/schema.sql").read_text())
            conn.executemany(
                "INSERT INTO fact_search_daily (date, keyword, clicks, impressions, ctr, position) "
                "VALUES (?, 'query', ?, ?, ?, ?)",
                [("2026-01-01", 1, 10, 10, 1),
                 ("2026-01-02", 9, 90, 10, 9)],
            )
            mark_source_real(conn, "gsc")
            conn.commit()
            conn.close()
            result = dashboard.collect({}, db)["search"]
            self.assertAlmostEqual(result["ctr"], 10)
            self.assertAlmostEqual(result["position"], 8.2)
            conn = sqlite3.connect(db)
            self.assertEqual(conn.execute(
                "SELECT value FROM meta WHERE key='gsc_dataset_mode'").fetchone()[0], "real")
            self.assertIsNone(conn.execute(
                "SELECT value FROM meta WHERE key='ga4_dataset_mode'").fetchone())
            conn.close()


class TestWebScan(unittest.TestCase):
    def test_charset_meta_and_header_do_not_create_false_finding(self):
        html = b'<html><head><meta charset="utf-8"></head><body><h1>Page</h1></body></html>'
        for headers, body in (
            ({"Content-Type": "text/html"}, html),
            ({"Content-Type": "text/html; charset=UTF-8"}, b"<html><body><h1>Page</h1></body></html>"),
        ):
            findings, _, _, _ = web_scan.audit_page("https://example.com/", 200, headers, body)
            self.assertNotIn("missing_charset", {finding["code"] for finding in findings})

    def test_flags_invalid_jsonld_and_header_noindex(self):
        html = (b'<html lang="vi"><head><title>Trang</title>'
                b'<meta name="description" content="Mo ta">'
                b'<script type="application/ld+json">{bad}</script></head>'
                b'<body><h1>Trang</h1></body></html>')
        findings, _, _, record = web_scan.audit_page(
            "https://example.com/", 200,
            {"Content-Type": "text/html", "X-Robots-Tag": "noindex"}, html)
        codes = {finding["code"] for finding in findings}
        self.assertIn("invalid_jsonld", codes)
        self.assertIn("x_robots_noindex", codes)
        self.assertEqual(record["h1"], ["Trang"])

    def test_crawls_internal_link_and_reports_http_error(self):
        pages = {
            "https://example.com/robots.txt": (404, {}, b""),
            "https://example.com/": (200, {"Content-Type": "text/html"},
                b'<html lang="en"><head><title>Home</title><meta name="description" content="Home"></head>'
                b'<body><h1>Home</h1><a href="/broken">Open</a><a href="https://other.example/x">Other</a></body></html>'),
            "https://example.com/broken": (404, {"Content-Type": "text/html"}, b""),
        }
        result = web_scan.scan("https://example.com", fetcher=pages.__getitem__)
        self.assertEqual(result["pages_scanned"], 2)
        self.assertTrue(any(i["code"] == "http_error" and i["url"].endswith("/broken")
                            for i in result["issues"]))

    def test_respects_robots(self):
        pages = {
            "https://example.com/robots.txt": (200, {}, b"User-agent: *\nDisallow: /private"),
            "https://example.com/": (200, {"Content-Type": "text/html"},
                b'<html><a href="/private">Private</a></html>'),
        }
        result = web_scan.scan("https://example.com/", fetcher=pages.__getitem__)
        self.assertTrue(any(i["code"] == "robots_blocked" for i in result["issues"]))

    def test_reads_sitemap_page_without_homepage_link(self):
        pages = {
            "https://example.com/robots.txt": (404, {}, b""),
            "https://example.com/sitemap.xml": (200, {},
                b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                b'<url><loc>https://example.com/orphan</loc></url></urlset>'),
            "https://example.com/": (200, {"Content-Type": "text/html"}, b"<html></html>"),
            "https://example.com/orphan": (200, {"Content-Type": "text/html"}, b"<html></html>"),
        }
        result = web_scan.scan("https://example.com/", fetcher=pages.__getitem__)
        self.assertEqual(result["pages_scanned"], 2)
        self.assertEqual(result["sitemap_urls_seen"], 1)
        self.assertTrue(any(i["code"] == "orphan_page" for i in result["issues"]))


class TestWebReview(unittest.TestCase):
    def test_sample_gsc_is_excluded_from_prioritization(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "analytics.sqlite"
            conn = sqlite3.connect(db)
            conn.executescript((ROOT / "07_ANALYTICS/schema.sql").read_text())
            conn.execute("INSERT INTO meta VALUES ('dataset_mode', 'sample')")
            conn.execute("INSERT INTO fact_search_daily VALUES "
                         "('2026-01-01', 'query', 10, 100, 10, 1, 'https://example.com/')")
            conn.commit()
            conn.close()
            metrics, gap = web_review.gsc_by_page(db)
            self.assertEqual(metrics, {})
            self.assertIn("chưa được xác nhận", gap)

    def test_review_names_coverage_and_does_not_infer_topic_authority(self):
        scan = {"website_url": "https://example.com/", "scanned_at": "2026-01-01T00:00:00Z",
                "pages_scanned": 1, "max_pages": 30, "remaining_urls": 4, "sitemap_urls_seen": 5,
                "pages": [{"url": "https://example.com/", "status": 200}], "issues": []}
        report = web_review.build_review(scan, {}, "GSC chưa kết nối")
        self.assertIn("1/30 trang", report)
        self.assertIn("chưa phải topic cluster", report)
        self.assertIn("GSC chưa kết nối", report)

    def test_citation_views_remain_separate_and_latest_period_is_used(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "analytics.sqlite"
            csv_file = Path(directory) / "citations.csv"
            conn = sqlite3.connect(db)
            conn.executescript((ROOT / "07_ANALYTICS/schema.sql").read_text())
            conn.execute("INSERT INTO meta VALUES ('dataset_mode', 'empty')")
            conn.commit()
            conn.close()
            with csv_file.open("w", newline="", encoding="utf-8") as output:
                writer = csv.writer(output)
                writer.writerow(sorted(ai_citations.FIELDS))
                for source, start, end, view, page, query, count in (
                    ("bing_ai_performance", "2026-11-01", "2026-11-07", "page", "https://example.com/", "", 5),
                    ("bing_ai_performance", "2026-11-01", "2026-11-07", "query", "", "plan", 5),
                    ("bing_ai_performance", "2026-11-08", "2026-11-14", "page", "https://example.com/", "", 8),
                ):
                    row = dict(zip(("source", "period_start", "period_end", "report_view",
                                    "page", "grounding_query", "citations"),
                                   (source, start, end, view, page, query, count)))
                    writer.writerow([row[field] for field in sorted(ai_citations.FIELDS)])
            self.assertEqual(ai_citations.ingest(csv_file, db), 0)
            by_page, gap = web_review.citations_by_page(db)
            self.assertIsNone(gap)
            self.assertEqual(by_page["https://example.com/"][0]["citations"], 8)
            conn = sqlite3.connect(db)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM fact_ai_citations").fetchone()[0], 3)
            conn.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
