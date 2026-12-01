
import geopandas as gpd
from shapely.geometry import box
from pathlib import Path

out_dir = Path("data/validation")
out_dir.mkdir(parents=True, exist_ok=True)

# Rural window centre, EPSG:32643
x = 473707.67
y = 3608399.70

window = gpd.GeoDataFrame(
    {
        "window_id": [4],
        "name": ["rural"],
        "width_m": [500],
        "height_m": [500],
    },
    geometry=[
        box(x - 250, y - 250, x + 250, y + 250)
    ],
    crs="EPSG:32643",
)

out_file = out_dir / "validation_window4.gpkg"

window.to_file(
    out_file,
    layer="windows",
    driver="GPKG",
)

print("Validation Window 4 created successfully!")
print("File:", out_file.resolve())
print("CRS: EPSG:32643")
print("Bounds:", window.total_bounds)
