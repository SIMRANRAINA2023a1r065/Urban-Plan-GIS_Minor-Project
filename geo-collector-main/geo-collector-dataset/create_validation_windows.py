
import geopandas as gpd
from shapely.geometry import box
from pathlib import Path

# Project output folder
out_dir = Path("data/validation")
out_dir.mkdir(parents=True, exist_ok=True)

# Confirmed centre, converted to EPSG:32643 metres
x = 486849.17
y = 3618044.26 

# Create an exact 500 m x 500 m square
window = gpd.GeoDataFrame(
    {
        "window_id": [2],
        "name": ["Colony-Ghandhinagar"],
        "width_m": [500],
        "height_m": [500],
    },
    geometry=[box(x - 250, y - 250, x + 250, y + 250)],
    crs="EPSG:32643",
)

# Save to a new file without modifying existing datasets
out_file = out_dir / "validation_windows.gpkg"

if out_file.exists():
    out_file.unlink()

window.to_file(
    out_file,
    layer="windows",
    driver="GPKG",
)

print("Window created successfully!")
print("Output:", out_file.resolve())
print("Name: Colony-Ghandhinagar")
print("Width: 500 metres")
print("Height: 500 metres")
print("CRS: EPSG:32643")
print("Bounds:", window.total_bounds)
