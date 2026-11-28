#!/usr/bin/env python3
"""Regression test cho data pipeline (không gọi API, không ghi DB).

Chạy:
    ./.venv/bin/python scripts/test_data_pipeline.py
"""

import importlib.util
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK_DIR = ROOT / "packs" / "web-analytics"
sys.path.insert(0, str(PACK_DIR))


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
