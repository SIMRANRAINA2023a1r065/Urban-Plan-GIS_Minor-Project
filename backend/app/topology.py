"""Topology checks for the buildings and roads layers (metric work in EPSG:32643)."""
import json
from pathlib import Path

import networkx as nx
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform as shp_transform
from shapely.strtree import STRtree

LAYERS = Path(__file__).resolve().parent.parent / "data" / "layers"
_to_utm = Transformer.from_crs(4326, 32643, always_xy=True).transform


def _load(name):
    fc = json.loads((LAYERS / f"{name}.geojson").read_text(encoding="utf-8"))
    geoms = []
    for f in fc["features"]:
        if f.get("geometry"):
            geoms.append(shp_transform(_to_utm, shape(f["geometry"])))
    return geoms


def _lines(geom):
    if geom.geom_type == "LineString":
        yield geom
    elif geom.geom_type == "MultiLineString":
        yield from geom.geoms


def topology_checks(min_overlap_m2=1.0):
    buildings = _load("buildings")
    roads = _load("roads")

    invalid_b = sum(1 for g in buildings if not g.is_valid)
    invalid_r = sum(1 for g in roads if not g.is_valid)

    tree = STRtree(buildings)
    overlaps = 0
    for i, g in enumerate(buildings):
        for j in tree.query(g):
            j = int(j)
            if j > i:
                try:
                    if g.intersection(buildings[j]).area > min_overlap_m2:
                        overlaps += 1
                except Exception:
                    pass

    G = nx.Graph()
    for g in roads:
        for ln in _lines(g):
            c = list(ln.coords)
            a = (round(c[0][0]), round(c[0][1]))
            b = (round(c[-1][0]), round(c[-1][1]))
            if G.has_edge(a, b):
                G[a][b]["length"] += ln.length
            else:
                G.add_edge(a, b, length=ln.length)
    comps = list(nx.connected_components(G))
    comp_len = [
        sum(d["length"] for _, _, d in G.subgraph(c).edges(data=True)) for c in comps
    ]
    return {
        "buildings_checked": len(buildings),
        "roads_checked": len(roads),
        "invalid_buildings": invalid_b,
        "invalid_roads": invalid_r,
        "overlapping_building_pairs": overlaps,
        "road_components": len(comps),
        "largest_road_component_km": round(max(comp_len) / 1000, 2) if comp_len else 0,
    }


if __name__ == "__main__":
    print(json.dumps(topology_checks(), indent=2))
