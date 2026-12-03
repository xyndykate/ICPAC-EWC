"""Minimal STAC 1.0.0 Collection/Item builders; production loads these into pgstac via eoAPI."""

STAC_VERSION = "1.0.0"
COLLECTION_ID = "icpac-flood-risk-demo"
_JSON = "application/json"


def build_collection(bbox, start_date):
    return {
        "type": "Collection",
        "stac_version": STAC_VERSION,
        "id": COLLECTION_ID,
        "description": "Synthetic demo: probabilistic flood risk by administrative unit.",
        "license": "CC0-1.0",
        "extent": {
            "spatial": {"bbox": [list(bbox)]},
            "temporal": {"interval": [[f"{start_date}T00:00:00Z", None]]},
        },
        "links": [{"rel": "self", "href": "./collection.json", "type": _JSON}],
    }


def build_item(issue_date, bbox, properties, assets):
    x0, y0, x1, y1 = bbox
    return {
        "type": "Feature",
        "stac_version": STAC_VERSION,
        "id": f"flood-risk-{issue_date}",
        "collection": COLLECTION_ID,
        "bbox": list(bbox),
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]],
        },
        "properties": {"datetime": f"{issue_date}T00:00:00Z", **properties},
        "assets": assets,
        "links": [
            {"rel": "self", "href": "./item.json", "type": _JSON},
            {"rel": "collection", "href": "./collection.json", "type": _JSON},
            {"rel": "root", "href": "./collection.json", "type": _JSON},
        ],
    }


def validate_item(item):
    """Cheap structural check for unit tests; CI runs the full JSON-schema validation."""
    required = {"type", "stac_version", "id", "geometry", "bbox", "properties", "assets", "links"}
    missing = required - set(item)
    if missing:
        raise ValueError(f"STAC item missing keys: {sorted(missing)}")
    if not item["properties"].get("datetime"):
        raise ValueError("STAC item needs properties.datetime")
    for name, asset in item["assets"].items():
        if not asset.get("href") or not asset.get("type"):
            raise ValueError(f"asset {name} needs href and type")
