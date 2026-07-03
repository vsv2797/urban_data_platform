import json
import shapefile
from pyproj import Transformer
from pathlib import Path

# Paths
SHP_PATH = "/Users/vavilla/files/Projects/urban-data-platform/SKH5_Statistische_Gliederung/SKH5_Stadtteile/SKH5_Stadtteile.shp"
OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
OUT_FILE = OUT_DIR / "stadtteile.geojson"

# Transformer: EPSG:25832 (UTM 32N) -> EPSG:4326 (WGS84)
# always_xy=True ensures output is (longitude, latitude)
transformer = Transformer.from_crs("epsg:25832", "epsg:4326", always_xy=True)

def transform_coords(coords):
    if not coords:
        return coords
    # Check if this is a single coordinate pair [x, y]
    if isinstance(coords[0], (int, float)):
        lon, lat = transformer.transform(coords[0], coords[1])
        return [round(lon, 6), round(lat, 6)]
    else:
        # Otherwise, recursively process nested lists of coordinates
        return [transform_coords(c) for c in coords]

def main():
    print(f"Reading shapefile: {SHP_PATH} ...")
    try:
        sf = shapefile.Reader(SHP_PATH)
    except Exception as e:
        print(f"Error opening shapefile: {e}")
        return

    features = []
    skipped_empty = 0

    print("Converting features to WGS84 GeoJSON...")
    for i, shape_rec in enumerate(sf.shapeRecords()):
        rec = shape_rec.record
        shape = shape_rec.shape

        # Extract fields
        # Field order based on our inspection:
        # 0: STADTTLNAM (Name of stadtteil)
        # 1: STADTTLNR (Number of stadtteil)
        # 2: STADTBZNAM (Name of stadtbezirk)
        # 3: STADTBZNR (Number of stadtbezirk)
        # 4: GEMEINDE (Municipality)
        # 5: SCALE
        # 6: SHAPE_Area
        name = rec[0]
        stadtbezirk = rec[2]

        # Filter out features with empty or invalid names (e.g. metadata or sliver polygons)
        if not name or str(name).strip() == "":
            skipped_empty += 1
            continue

        # Get geometry and reproject
        geo_interface = shape.__geo_interface__
        try:
            geo_interface["coordinates"] = transform_coords(geo_interface["coordinates"])
        except Exception as e:
            print(f"Warning: failed to reproject geometry for index {i} ({name}): {e}")
            continue

        # Build standard GeoJSON Feature
        feature = {
            "type": "Feature",
            "properties": {
                "name": name.strip(),
                "stadtbezirk": stadtbezirk.strip() if stadtbezirk else ""
            },
            "geometry": geo_interface
        }
        features.append(feature)

    # Write output GeoJSON
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    geojson_collection = {
        "type": "FeatureCollection",
        "features": features
    }

    print(f"Writing output to {OUT_FILE}...")
    OUT_FILE.write_text(json.dumps(geojson_collection, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Done! Converted {len(features)} districts. Skipped {skipped_empty} empty helper/sliver records.")

if __name__ == "__main__":
    main()
