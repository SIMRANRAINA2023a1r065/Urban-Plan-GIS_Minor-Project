"""Load the pre-processed Jammu GeoJSON datasets from ./data into ./data/layers/ for app.main."""

import json
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform as shp_transform

from app import db

DATA_DIR = Path(__file__).resolve().parent / "data"
LAYER_DIR = DATA_DIR / "layers"
META_FILE = DATA_DIR / "meta.json"
SRC_CRS = "EPSG:32643"
DST_CRS = "EPSG:4326"
POOR_DIST_M = 100.0

_to_wgs84 = Transformer.from_crs(SRC_CRS, DST_CRS, always_xy=True)


def _reproject(geom_dict: dict) -> dict:
    return mapping(shp_transform(_to_wgs84.transform, shape(geom_dict)))


def _write_fc(path: Path, features: list[dict]) -> None:
    path.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}),
        encoding="utf-8",
    )


def seed() -> dict:
    LAYER_DIR.mkdir(parents=True, exist_ok=True)

    buildings_raw = json.loads((DATA_DIR / "buildings_access.geojson").read_text(encoding="utf-8"))["features"]
    roads_raw = json.loads((DATA_DIR / "road_network.geojson").read_text(encoding="utf-8"))["features"]
    settlements_raw = json.loads((DATA_DIR / "settlements_access.geojson").read_text(encoding="utf-8"))["features"]

    buildings_feats = []
    conn_feats = []
    dists = []
    poor_count = 0

    for idx, feat in enumerate(buildings_raw, start=1):
        geom_utm = shape(feat["geometry"])
        geom_wgs = _reproject(feat["geometry"])
        props = feat.get("properties") or {}
        area_m2 = round(geom_utm.area, 1)
        dist_m = round(float(props.get("access_m", 0.0)), 1)
        in_main = bool(props.get("in_main", True))
        is_poor = (not in_main) or (dist_m > POOR_DIST_M)

        dists.append(dist_m)
        if is_poor:
            poor_count += 1

        buildings_feats.append(
            {
                "type": "Feature",
                "geometry": geom_wgs,
                "properties": {
                    "id": idx,
                    "area_m2": area_m2,
                    "window": props.get("window"),
                    "building": props.get("building"),
                    "name": props.get("name"),
                    "source": props.get("source"),
                },
            }
        )
        conn_feats.append(
            {
                "type": "Feature",
                "geometry": geom_wgs,
                "properties": {
                    "id": idx,
                    "area_m2": area_m2,
                    "dist_to_road": dist_m,
                    "in_main": in_main,
                    "poor": is_poor,
                    "window": props.get("window"),
                },
            }
        )

    roads_feats = []
    for idx, feat in enumerate(roads_raw, start=1):
        geom_utm = shape(feat["geometry"])
        props = feat.get("properties") or {}
        length_m = round(float(props.get("length_m") or geom_utm.length), 1)
        roads_feats.append(
            {
                "type": "Feature",
                "geometry": _reproject(feat["geometry"]),
                "properties": {
                    "id": idx,
                    "length_m": length_m,
                    "source": props.get("source"),
                    "window": props.get("window"),
                },
            }
        )

    settlements_feats = []
    poor_settlements = 0
    for idx, feat in enumerate(settlements_raw, start=1):
        props = feat.get("properties") or {}
        is_poor = bool(props.get("poor", False))
        if is_poor:
            poor_settlements += 1
        settlements_feats.append(
            {
                "type": "Feature",
                "geometry": _reproject(feat["geometry"]),
                "properties": {
                    "id": idx,
                    "sid": props.get("sid"),
                    "window": props.get("window"),
                    "buildings": int(props.get("n_bld", 0)),
                    "mean_dist_m": round(float(props.get("med_access", 0.0)), 1),
                    "pct_poor": round(float(props.get("share_far", 0.0)) * 100.0, 1),
                    "poorly_connected": is_poor,
                },
            }
        )

    _write_fc(LAYER_DIR / "buildings.geojson", buildings_feats)
    _write_fc(LAYER_DIR / "roads.geojson", roads_feats)
    _write_fc(LAYER_DIR / "buildings_connectivity.geojson", conn_feats)
    _write_fc(LAYER_DIR / "settlements.geojson", settlements_feats)

    meta = json.loads(META_FILE.read_text(encoding="utf-8")) if META_FILE.exists() else {}
    n_bld = len(buildings_feats)
    meta["connectivity"] = {
        "max_dist_m": POOR_DIST_M,
        "buildings_checked": n_bld,
        "poorly_connected": poor_count,
        "pct_poorly_connected": round(100.0 * poor_count / max(n_bld, 1), 1),
        "mean_dist_m": round(sum(dists) / max(len(dists), 1), 1),
        "settlements": len(settlements_feats),
        "poor_settlements": poor_settlements,
    }
    META_FILE.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    if db.db_enabled():
        db.init_db()
        db.save_layer_db("buildings", {"type": "FeatureCollection", "features": buildings_feats})
        db.save_layer_db("roads", {"type": "FeatureCollection", "features": roads_feats})
        db.save_layer_db("buildings_connectivity", {"type": "FeatureCollection", "features": conn_feats})
        db.save_layer_db("settlements", {"type": "FeatureCollection", "features": settlements_feats})
        db.save_meta_db(meta)

    return {
        "database": "postgis" if db.db_enabled() else "file",
        "buildings": len(buildings_feats),
        "roads": len(roads_feats),
        "buildings_connectivity": len(conn_feats),
        "settlements": len(settlements_feats),
        "connectivity": meta["connectivity"],
    }


if __name__ == "__main__":
    print(json.dumps(seed(), indent=2))
