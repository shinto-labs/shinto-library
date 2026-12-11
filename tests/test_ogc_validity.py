"""Unit tests for OGC geometry validity helpers."""

from __future__ import annotations

import unittest

from shinto.qc.expression_eval import clear_expression_cache, evaluate, evaluate_bool
from shinto.qc.ogc_validity import (
    geometries_ogc_invalid_reason,
    geometries_ogc_valid,
    reason_to_nl,
    validate_geo,
)

_VALID_POLYGON = {
    "type": "Polygon",
    "coordinates": [[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.0, 0.0]]],
}

# Bow-tie / self-intersecting ring
_INVALID_BOWTIE = {
    "type": "Polygon",
    "coordinates": [[[0.0, 0.0], [1.0, 1.0], [0.0, 1.0], [1.0, 0.0], [0.0, 0.0]]],
}

_POINT = {"type": "Point", "coordinates": [5.0, 52.0]}


class TestOgcValidity(unittest.TestCase):
    """Shapely-backed OGC validity + Dutch mapping."""

    def setUp(self):
        clear_expression_cache()

    def tearDown(self):
        clear_expression_cache()

    def test_valid_polygon_geo_array(self):
        geo = [{"geometry": _VALID_POLYGON}]
        result = validate_geo(geo)
        self.assertTrue(result["valid"])
        self.assertEqual(result["checked"], 1)
        self.assertEqual(result["issues"], [])
        self.assertTrue(geometries_ogc_valid(geo))
        self.assertIsNone(geometries_ogc_invalid_reason(geo))

    def test_bowtie_returns_dutch_reason(self):
        geo = [{"geometry": _INVALID_BOWTIE}]
        result = validate_geo(geo)
        self.assertFalse(result["valid"])
        self.assertEqual(len(result["issues"]), 1)
        issue = result["issues"][0]
        self.assertEqual(issue["index"], 0)
        self.assertIn("Self-intersection", issue["reasonEn"])
        self.assertEqual(issue["reasonNl"], "Zelfdoorsnijding")
        self.assertFalse(geometries_ogc_valid(geo))
        self.assertEqual(geometries_ogc_invalid_reason(geo), "Zelfdoorsnijding")

    def test_point_skipped_counts_as_valid(self):
        geo = [{"geometry": _POINT}]
        result = validate_geo(geo)
        self.assertTrue(result["valid"])
        self.assertEqual(result["checked"], 0)

    def test_bare_geometry_input(self):
        result = validate_geo(_INVALID_BOWTIE)
        self.assertFalse(result["valid"])
        self.assertEqual(result["issues"][0]["reasonNl"], "Zelfdoorsnijding")

    def test_reason_to_nl_fallback(self):
        self.assertEqual(reason_to_nl("Valid Geometry"), "Geldige geometrie")
        self.assertTrue(reason_to_nl("Something Unknown").startswith("Ongeldige geometrie"))

    def test_expression_helpers(self):
        ctx_ok = {"geo": [{"geometry": _VALID_POLYGON}]}
        ctx_bad = {"geo": [{"geometry": _INVALID_BOWTIE}]}
        self.assertTrue(evaluate_bool("geometries_ogc_valid(geo)", ctx_ok))
        self.assertFalse(evaluate_bool("geometries_ogc_valid(geo)", ctx_bad))
        self.assertEqual(
            evaluate("geometries_ogc_invalid_reason(geo)", ctx_bad),
            "Zelfdoorsnijding",
        )
        self.assertTrue(
            evaluate_bool(
                "not has_polygon_geometry(geo) or geometries_ogc_valid(geo)",
                ctx_ok,
            )
        )
        self.assertFalse(
            evaluate_bool(
                "not has_polygon_geometry(geo) or geometries_ogc_valid(geo)",
                ctx_bad,
            )
        )


if __name__ == "__main__":
    unittest.main()
