"""Automated spatial summary report (HTML, print-friendly)."""
import json
from datetime import date
from html import escape
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform as shp_transform

from .topology import topology_checks

router = APIRouter()
LAYERS = Path(__file__).resolve().parent.parent / "data" / "layers"
_to_utm = Transformer.from_crs(4326, 32643, always_xy=True).transform


def _load(name):
    p = LAYERS / f"{name}.geojson"
    if not p.exists():
        return []
    return json.loads(p.read_text(encoding="utf-8")).get("features", [])


def _area(f):
    v = (f.get("properties") or {}).get("area_m2")
    if v is not None:
        return float(v)
    return shp_transform(_to_utm, shape(f["geometry"])).area


def _length(f):
    v = (f.get("properties") or {}).get("length_m")
    if v is not None:
        return float(v)
    return shp_transform(_to_utm, shape(f["geometry"])).length


def _truthy(v):
    return v is True or v == 1 or str(v).lower() in ("1", "true")


@router.get("/api/report", response_class=HTMLResponse)
def report(window: str = "all"):
    buildings = _load("buildings")
    roads = _load("roads")
    conn = _load("buildings_connectivity")
    sett = _load("settlements")
    new = _load("change_new")
    lost = _load("change_lost")
    if window != "all":
        new = [f for f in new if f["properties"].get("window") == window]
        lost = [f for f in lost if f["properties"].get("window") == window]

    n_b = len(buildings)
    built = sum(_area(f) for f in buildings if f.get("geometry"))
    road_km = sum(_length(f) for f in roads if f.get("geometry")) / 1000

    dists = [
        float(f["properties"]["dist_to_road"])
        for f in conn
        if (f.get("properties") or {}).get("dist_to_road") is not None
    ]
    w50 = sum(1 for d in dists if d <= 50)
    w100 = sum(1 for d in dists if d <= 100)
    pct50 = 100 * w50 / len(dists) if dists else 0
    pct100 = 100 * w100 / len(dists) if dists else 0
    flagged = sum(1 for f in sett if _truthy(f["properties"].get("poorly_connected")))

    new_m2 = sum(_area(f) for f in new if f.get("geometry"))
    lost_m2 = sum(_area(f) for f in lost if f.get("geometry"))

    terr = ""
    try:
        t = topology_checks()
    except Exception as e:
        t = None
        terr = escape(str(e))

    def row(k, v):
        return f"<tr><td>{escape(k)}</td><td><b>{escape(str(v))}</b></td></tr>"

    if t:
        topo_rows = (
            row("Invalid building geometries", t["invalid_buildings"])
            + row("Invalid road geometries", t["invalid_roads"])
            + row("Building pairs overlapping by more than 1 m\u00b2", t["overlapping_building_pairs"])
            + row("Road network fragments (2 m snapping tolerance)", t["road_components"])
            + row("Largest connected road fragment (km)", t["largest_road_component_km"])
        )
    else:
        topo_rows = row("Topology checks", "unavailable: " + terr)

    html = f"""<!doctype html><html><head><meta charset="utf-8">
<title>Spatial Summary Report</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;max-width:820px;margin:30px auto;padding:0 16px;color:#0f172a}}
h1{{font-size:24px;margin-bottom:2px}} h2{{font-size:16px;margin-top:26px;border-bottom:1px solid #cbd5e1;padding-bottom:4px}}
table{{border-collapse:collapse;width:100%}} td{{padding:6px 8px;border-bottom:1px solid #e2e8f0}}
td:last-child{{text-align:right}} .note{{background:#fef3c7;padding:10px;border-radius:6px;font-size:13px}}
.small{{color:#475569;font-size:12px}}
@media print{{body{{margin:0;max-width:none}} h2{{page-break-after:avoid}} table{{page-break-inside:avoid}}}}
</style></head><body>
<h1>Urban Planning Intelligence: Spatial Summary Report</h1>
<div class="small">Generated {date.today().isoformat()} | Study window: {escape(window)}</div>

<h2>1. Study area and data sources</h2>
<p>Jammu district study windows, derived from satellite imagery. Buildings are model-predicted
(U-Net); roads combine OpenStreetMap and predicted roads. All areas and lengths are metric (EPSG:32643).</p>

<h2>2. Buildings</h2><table>{row("Buildings", f"{n_b:,}")}{row("Built-up area (m\u00b2)", f"{built:,.1f}")}</table>

<h2>3. Roads</h2><table>{row("Road segments", len(roads))}{row("Total length (km)", f"{road_km:,.1f}")}</table>

<h2>4. Accessibility</h2><table>
{row("Buildings analysed", f"{len(dists):,}")}
{row("Within 50 m of a road", f"{w50:,} ({pct50:.1f}%)")}
{row("Within 100 m of a road", f"{w100:,} ({pct100:.1f}%)")}
{row("Settlements", len(sett))}{row("Poorly connected settlements", flagged)}</table>

<h2>5. Topology validation</h2><table>{topo_rows}</table>

<h2>6. Change candidates (unverified)</h2><table>
{row("New-building candidates", f"{len(new)} ({new_m2:,.0f} m\u00b2)")}
{row("Lost-building candidates", f"{len(lost)} ({lost_m2:,.0f} m\u00b2)")}</table>
<p class="small">The window filter applies to change candidates only.</p>

<h2>7. Limitations</h2>
<div class="note">Prototype. Model IoU 0.44. Four study windows. Satellite imagery.
Change results are candidates, not verified.</div>
</body></html>"""
    return HTMLResponse(html)
