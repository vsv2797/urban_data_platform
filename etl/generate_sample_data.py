"""
generate_sample_data.py

Produces two GeoJSON files that LOOK like a real Hannover open-data
export, so the pipeline can be built and tested end-to-end today:

  data/sample/stadtteile.geojson     -- district polygons (WGS84)
  data/sample/urban_assets.geojson   -- point assets (WGS84)

*** These are SYNTHETIC placeholder shapes (simple squares) around the
*** approximate real centroids of actual Hannover Stadtteile. They are
*** NOT the official district boundaries.
***
*** To use real data: download Stadtteile + an asset layer (e.g.
*** Spielplaetze) from https://www.opengeodata-hannover.de/, save as
*** GeoJSON (EPSG:4326) into data/raw/stadtteile.geojson and
*** data/raw/urban_assets.geojson, then run load_data.py with
*** --source raw instead of --source sample. No other code changes.
"""

import json
import random
from pathlib import Path

random.seed(42)

# Approximate real centroids (lon, lat) of a handful of Hannover Stadtteile.
DISTRICTS = {
    "Mitte":         (9.7382, 52.3759),
    "Nordstadt":     (9.7300, 52.3890),
    "Linden-Mitte":  (9.7010, 52.3705),
    "Suedstadt":     (9.7520, 52.3600),
    "Vahrenwald":    (9.7520, 52.3950),
    "List":          (9.7550, 52.3850),
    "Kleefeld":      (9.7720, 52.3900),
    "Doehren":       (9.7550, 52.3500),
    "Ricklingen":    (9.6900, 52.3500),
    "Bothfeld":      (9.7900, 52.4100),
}
STADTBEZIRK = {
    "Mitte": "Mitte", "Nordstadt": "Mitte", "Linden-Mitte": "Linden-Limmer",
    "Suedstadt": "Suedstadt-Bult", "Vahrenwald": "Vahrenwald-List",
    "List": "Vahrenwald-List", "Kleefeld": "Buchholz-Kleefeld",
    "Doehren": "Doehren-Wuelfel", "Ricklingen": "Ricklingen",
    "Bothfeld": "Bothfeld-Vahrenheide",
}

HALF_SIDE_DEG = 0.010  # ~1.1km half-side square around each centroid

ASSET_TYPES = ["spielplatz", "baum", "ladesaeule", "fahrradabstellanlage"]
CONDITIONS = ["gut", "gut", "gut", "mittel", "mittel", "schlecht"]  # weighted


def make_square(lon, lat, half_side):
    return [[
        [lon - half_side, lat - half_side],
        [lon + half_side, lat - half_side],
        [lon + half_side, lat + half_side],
        [lon - half_side, lat + half_side],
        [lon - half_side, lat - half_side],
    ]]


def build_stadtteile():
    features = []
    for name, (lon, lat) in DISTRICTS.items():
        features.append({
            "type": "Feature",
            "properties": {"name": name, "stadtbezirk": STADTBEZIRK[name]},
            "geometry": {"type": "Polygon", "coordinates": make_square(lon, lat, HALF_SIDE_DEG)},
        })
    return {"type": "FeatureCollection", "features": features}


def build_assets(n=140):
    lons = [c[0] for c in DISTRICTS.values()]
    lats = [c[1] for c in DISTRICTS.values()]
    lon_min, lon_max = min(lons) - HALF_SIDE_DEG, max(lons) + HALF_SIDE_DEG
    lat_min, lat_max = min(lats) - HALF_SIDE_DEG, max(lats) + HALF_SIDE_DEG

    features = []
    for i in range(n):
        lon = random.uniform(lon_min, lon_max)
        lat = random.uniform(lat_min, lat_max)
        asset_type = random.choice(ASSET_TYPES)
        features.append({
            "type": "Feature",
            "properties": {
                "asset_type": asset_type,
                "name": f"{asset_type}_{i:03d}",
                "condition": random.choice(CONDITIONS),
            },
            "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
        })
    return {"type": "FeatureCollection", "features": features}


if __name__ == "__main__":
    out_dir = Path(__file__).resolve().parent.parent / "data" / "sample"
    out_dir.mkdir(parents=True, exist_ok=True)

    (out_dir / "stadtteile.geojson").write_text(json.dumps(build_stadtteile(), indent=2))
    (out_dir / "urban_assets.geojson").write_text(json.dumps(build_assets(), indent=2))

    print(f"Wrote sample data to {out_dir}")
