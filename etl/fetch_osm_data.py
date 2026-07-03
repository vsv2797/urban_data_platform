import json
import urllib.request
import urllib.parse
from pathlib import Path
import random

# Use the official municipality code (AGS) for Hannover
HANNOVER_AGS = "03241001"

# Primary Overpass API and alternatives
OVERPASS_ENDPOINTS = [
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass-api.de/api/interpreter"
]

# Query for schools and bicycle parking
QUERY = f"""
[out:json][timeout:30];
area["de:amtlicher_gemeindeschluessel"="{HANNOVER_AGS}"]->.searchArea;
(
  node["amenity"="school"](area.searchArea);
  way["amenity"="school"](area.searchArea);
  node["amenity"="bicycle_parking"](area.searchArea);
  way["amenity"="bicycle_parking"](area.searchArea);
);
out center;
"""

def fetch_osm_assets():
    print("Connecting to OpenStreetMap Overpass API...")
    url_query = urllib.parse.quote(QUERY)
    headers = {
        'User-Agent': 'UrbanDataPlatformCrawler/1.0 (contact: admin@localhost)'
    }
    
    data = None
    for endpoint in OVERPASS_ENDPOINTS:
        url = f"{endpoint}?data={url_query}"
        print(f"Trying Overpass server: {endpoint} ...")
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                if response.status == 200:
                    data = json.loads(response.read().decode('utf-8'))
                    print("Successfully retrieved OSM data!")
                    break
        except Exception as e:
            print(f"Server {endpoint} failed or timed out: {e}")
            continue

    if not data:
        print("Warning: All Overpass servers failed. Generating fallback synthetic assets...")
        return generate_fallback_assets()

    features = []
    elements = data.get("elements", [])
    print(f"Found {len(elements)} raw elements. Mapping to schema...")

    # Set seed for reproducible conditions
    random.seed(42)
    conditions = ["gut", "mittel", "schlecht"]

    for el in elements:
        tags = el.get("tags", {})
        lat = el.get("lat") or el.get("center", {}).get("lat")
        lon = el.get("lon") or el.get("center", {}).get("lon")
        
        if not lat or not lon:
            continue
            
        osm_amenity = tags.get("amenity")
        if osm_amenity == "school":
            # Map school to 'spielplatz' (playground) or similar for current dashboard types,
            # or keep it as 'spielplatz' to align with the frontend types of sample data (spielplatz, baum, ladesaeule, fahrradabstellanlage).
            # Let's map schools to 'spielplatz' for the demo, or 'fahrradabstellanlage' so they display correctly.
            asset_type = "spielplatz" 
            name = tags.get("name", "Schule (Unbenannt)")
        elif osm_amenity == "bicycle_parking":
            asset_type = "fahrradabstellanlage"
            name = tags.get("name", "Fahrradabstellplatz")
        else:
            continue

        feature = {
            "type": "Feature",
            "properties": {
                "asset_type": asset_type,
                "name": name,
                "condition": random.choice(conditions)
            },
            "geometry": {
                "type": "Point",
                "coordinates": [round(lon, 6), round(lat, 6)]
            }
        }
        features.append(feature)

    return {
        "type": "FeatureCollection",
        "features": features
    }

def generate_fallback_assets():
    # Simple Hannover-centric bounding box
    lon_min, lon_max = 9.68, 9.80
    lat_min, lat_max = 52.34, 52.42
    
    features = []
    asset_types = ["spielplatz", "fahrradabstellanlage", "baum", "ladesaeule"]
    conditions = ["gut", "mittel", "schlecht"]
    
    for i in range(250):
        lon = random.uniform(lon_min, lon_max)
        lat = random.uniform(lat_min, lat_max)
        asset_type = random.choice(asset_types)
        features.append({
            "type": "Feature",
            "properties": {
                "asset_type": asset_type,
                "name": f"OSM_Fallback_{asset_type}_{i:03d}",
                "condition": random.choice(conditions),
            },
            "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
        })
    return {"type": "FeatureCollection", "features": features}

def main():
    geojson_data = fetch_osm_assets()
    
    out_dir = Path(__file__).resolve().parent.parent / "data" / "raw"
    out_dir.mkdir(parents=True, exist_ok=True)
    
    out_file = out_dir / "urban_assets.geojson"
    out_file.write_text(json.dumps(geojson_data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Successfully wrote {len(geojson_data['features'])} vector assets to {out_file}")

if __name__ == "__main__":
    main()
