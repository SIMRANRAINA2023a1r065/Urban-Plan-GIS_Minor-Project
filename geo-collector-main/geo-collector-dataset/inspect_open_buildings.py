
import csv
import gzip

path = (
    r"data\open_buildings"
    r"\open_buildings_v3_polygons_your_own_wkt_polygon.csv.gz"
)

count = 0
invalid = 0
inside = 0
low_confidence = 0
min_lat = min_lon = float("inf")
max_lat = max_lon = float("-inf")
confidence_sum = 0.0
confidence_min = float("inf")
confidence_max = float("-inf")

# Approximate study-area rectangle
west, south = 74.311885, 32.475727
east, north = 75.167588, 33.071277

with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)

    print("Columns:", reader.fieldnames)

    for row in reader:
        try:
            lat = float(row["latitude"])
            lon = float(row["longitude"])
            conf = float(row["confidence"])

            count += 1
            min_lat = min(min_lat, lat)
            max_lat = max(max_lat, lat)
            min_lon = min(min_lon, lon)
            max_lon = max(max_lon, lon)

            if west <= lon <= east and south <= lat <= north:
                inside += 1

            confidence_sum += conf
            confidence_min = min(confidence_min, conf)
            confidence_max = max(confidence_max, conf)

            if conf < 0.5:
                low_confidence += 1

        except (ValueError, TypeError, KeyError):
            invalid += 1

print("\n--- Open Buildings inspection ---")
print("Valid records:", count)
print("Invalid records:", invalid)
print("Within study rectangle:", inside)
print("Outside study rectangle:", count - inside)

if count:
    print("Latitude range:", min_lat, "to", max_lat)
    print("Longitude range:", min_lon, "to", max_lon)
    print("Minimum confidence:", confidence_min)
    print("Maximum confidence:", confidence_max)
    print("Average confidence:", round(confidence_sum / count, 4))
    print("Records with confidence below 0.5:", low_confidence)
