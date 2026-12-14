"""OGC geometry validity checks via Shapely / GEOS, with Dutch reason strings."""

from __future__ import annotations

import json
from typing import Any

from shapely import from_geojson, is_valid, is_valid_reason
from shapely.errors import GEOSException, ShapelyError

# GEOS reason fragments (English) → Dutch user-facing messages.
# Matching is case-insensitive substring against shapely.is_valid_reason().
_REASON_NL: tuple[tuple[str, str], ...] = (
    ("valid geometry", "Geldige geometrie"),
    ("too few points", "Te weinig punten in de geometrie"),
    ("invalid coordinate", "Ongeldige coördinaat"),
    ("ring self-intersection", "Zelfdoorsnijding van een ring"),
    ("self-intersection", "Zelfdoorsnijding"),
    ("hole lies outside shell", "Holte ligt buiten de buitenring"),
    ("holes are nested", "Holtes zijn genest"),
    ("interior is disconnected", "Binnengebied is niet aaneengesloten"),
    ("nested shells", "Geneste buitenringen"),
    ("duplicate rings", "Dubbele ringen"),
    ("ring is not closed", "Ring is niet gesloten"),
    ("invalid number of points", "Te weinig punten in de geometrie"),
    ("illegalargumentexception", "Ongeldige coördinaat"),
)

_FALLBACK_NL = "Ongeldige geometrie (OGC)"

_POLYGON_TYPES = frozenset({"Polygon", "MultiPolygon"})


def reason_to_nl(reason_en: str | None) -> str:
    """Map a GEOS / Shapely English validity reason to Dutch."""
    if not reason_en:
        return _FALLBACK_NL
    lowered = reason_en.lower()
    for fragment, dutch in _REASON_NL:
        if fragment in lowered:
            return dutch
    return f"{_FALLBACK_NL}: {reason_en}"


def _iter_geometries(geo: Any) -> list[tuple[int, dict[str, Any]]]:
    """Normalize input to a list of (index, GeoJSON geometry dict)."""
    if geo is None:
        return []

    # Single GeoJSON geometry
    if isinstance(geo, dict) and "type" in geo and "coordinates" in geo:
        return [(0, geo)]

    # Feature
    if isinstance(geo, dict) and geo.get("type") == "Feature":
        geometry = geo.get("geometry")
        if isinstance(geometry, dict):
            return [(0, geometry)]
        return []

    # FeatureCollection
    if isinstance(geo, dict) and geo.get("type") == "FeatureCollection":
        out: list[tuple[int, dict[str, Any]]] = []
        for index, feature in enumerate(geo.get("features") or []):
            geometry = (feature or {}).get("geometry")
            if isinstance(geometry, dict):
                out.append((index, geometry))
        return out

    # project.data.geo: [{ geometry: {...} }, ...]
    if isinstance(geo, list):
        out = []
        for index, item in enumerate(geo):
            if not isinstance(item, dict):
                continue
            geometry = item.get("geometry")
            if isinstance(geometry, dict) and "type" in geometry:
                out.append((index, geometry))
            elif "type" in item and "coordinates" in item:
                out.append((index, item))
        return out

    return []


def validate_geometry(geometry: dict[str, Any]) -> dict[str, Any]:
    """Validate one GeoJSON geometry. Non-polygon types are treated as valid/N/A."""
    geometry_type = geometry.get("type")
    if geometry_type not in _POLYGON_TYPES:
        return {
            "valid": True,
            "geometryType": geometry_type,
            "reasonEn": None,
            "reasonNl": None,
            "skipped": True,
        }

    try:
        shape = from_geojson(json.dumps(geometry))
    except (TypeError, ValueError, GEOSException, ShapelyError) as exc:
        reason_en = str(exc) or "Invalid Coordinate"
        return {
            "valid": False,
            "geometryType": geometry_type,
            "reasonEn": reason_en,
            "reasonNl": reason_to_nl(reason_en),
            "skipped": False,
        }

    if is_valid(shape):
        return {
            "valid": True,
            "geometryType": geometry_type,
            "reasonEn": "Valid Geometry",
            "reasonNl": reason_to_nl("Valid Geometry"),
            "skipped": False,
        }

    reason_en = is_valid_reason(shape) or "Invalid Geometry"
    return {
        "valid": False,
        "geometryType": geometry_type,
        "reasonEn": reason_en,
        "reasonNl": reason_to_nl(reason_en),
        "skipped": False,
    }


def validate_geo(geo: Any) -> dict[str, Any]:
    """
    Validate project geo payload or a bare GeoJSON geometry.

    Returns:
        {
          "valid": bool,  # True when every checked polygon is valid (or none to check)
          "issues": [{ index, geometryType, reasonEn, reasonNl }],
        }

    """
    issues: list[dict[str, Any]] = []
    checked = 0

    for index, geometry in _iter_geometries(geo):
        result = validate_geometry(geometry)
        if result.get("skipped"):
            continue
        checked += 1
        if not result["valid"]:
            issues.append(
                {
                    "index": index,
                    "geometryType": result["geometryType"],
                    "reasonEn": result["reasonEn"],
                    "reasonNl": result["reasonNl"],
                }
            )

    return {
        "valid": len(issues) == 0,
        "checked": checked,
        "issues": issues,
    }


def geometries_ogc_valid(geo: Any) -> bool:
    """QC helper: True when all polygon geometries in geo are OGC-valid."""
    return bool(validate_geo(geo)["valid"])


def geometries_ogc_invalid_reason(geo: Any) -> str | None:
    """QC helper: first Dutch invalid reason, or None when valid / nothing to check."""
    result = validate_geo(geo)
    if result["valid"]:
        return None
    issues = result.get("issues") or []
    if not issues:
        return None
    return issues[0].get("reasonNl") or _FALLBACK_NL
