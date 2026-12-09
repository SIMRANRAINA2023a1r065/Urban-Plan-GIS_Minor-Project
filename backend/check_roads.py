import json
from app.db import _connect

with _connect() as conn, conn.cursor() as cur:
    cur.execute("SELECT properties->>'source' AS src, COUNT(*) AS n "
                "FROM layer_features WHERE layer_name='roads' GROUP BY 1")
    print("PostGIS roads by source:", cur.fetchall())

d = json.load(open(r"data\layers\roads.geojson"))
print("data/layers/roads.geojson features:", len(d["features"]))

d2 = json.load(open(r"data\road_network.geojson"))
print("data/road_network.geojson features:", len(d2["features"]))