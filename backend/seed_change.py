"""Merge sunjwan/rspura change candidates into change_new and change_lost layers."""
import json
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform as shp_transform

from app import db

DATA = Path("data")
OUT = DATA / "layers"
OUT.mkdir(exist_ok=True)

WINDOWS = ["sunjwan", "rspura"]
_to_wgs84 = Transformer.from_crs(32643, 4326, always_xy=True).transform
_to_utm = Transformer.from_crs(4326, 32643, always_xy=True).transform


def _first_xy(geom):
    c = geom["coordinates"]
    while isinstance(c[0], (list, tuple)):
        c = c[0]
    return c


def build(kind):
    feats = []
    for w in WINDOWS:
        fc = json.loads((DATA / f"{w}_{kind}.geojson").read_text(encoding="utf-8"))
        for f in fc["features"]:
            geom = f.get("geometry")
            if not geom:
                continue
            x, y = _first_xy(geom)[:2]
            if abs(x) > 180 or abs(y) > 90:
                g_utm = shape(geom)
                geom = mapping(shp_transform(_to_wgs84, g_utm))
            else:
                g_utm = shp_transform(_to_utm, shape(geom))
            props = dict(f.get("properties") or {})
            props["window"] = w
            props["status"] = "candidate"
            props["area_m2"] = round(g_utm.area, 1)
            feats.append({"type": "Feature", "geometry": geom, "properties": props})
    return {"type": "FeatureCollection", "features": feats}


if __name__ == "__main__":
    summary = {"database": "postgis" if db.db_enabled() else "file"}
    for name, kind in [("change_new", "new"), ("change_lost", "lost")]:
        fc = build(kind)
        (OUT / f"{name}.geojson").write_text(json.dumps(fc), encoding="utf-8")
        if db.db_enabled():
            db.save_layer_db(name, fc)
        summary[name] = len(fc["features"])
        summary[name + "_area_m2"] = round(sum(f["properties"]["area_m2"] for f in fc["features"]))
    print(json.dumps(summary, indent=2))
