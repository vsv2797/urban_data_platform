# Technical Documentation: Hannover Urban Data Platform & GDI Stack

This document provides a comprehensive, professional explanation of the Geodata Infrastructure (GDI) and Urban Data Platform stack built for the City of Hannover. It covers the data acquisition, ETL transformation pipeline, database management (PostGIS), containerized orchestration (Docker/Colima), and frontend applications (WebGIS and Dashboard).

---

## Table of Contents
1. **Architecture Overview & GDI Design**
2. **Data Sources & Acquisition**
3. **Geospatial Data Formats: GeoJSON, Shapefile, and Others**
4. **ETL Data Pipelines & Reprojection**
5. **Database Management & Spatial SQL (PostGIS)**
6. **Containerization: Docker, Colima, and Ports**
7. **Frontend Applications: WebGIS & Dashboard**
8. **Next Steps & Professional Recommendations**

---

## 1. Architecture Overview & GDI Design

A modern Geodata Infrastructure (GDI) is built upon the principle of separation of concerns. This platform is structured into four distinct layers:

```
[ Data Ingest ] --> [ PostGIS Database ] --> [ GeoServer (OGC WMS/WFS) ] --> [ WebGIS / Dashboard ]
(python scripts)     (raw -> staging      (WMS: Map tiles)               (HTML, CSS, JS, Leaflet)
                      -> core -> marts)   (WFS: Vector features)         (Chart.js)
```

1. **Ingestion Layer:** Python scripts running on the host machine ingest raw data, sanitize it, reproject it if necessary, and load it into PostgreSQL.
2. **Storage & Processing Layer (PostGIS):** A PostgreSQL database extended with PostGIS. It stores spatial data as geometries, runs spatial indexes (GiST), and performs database-level spatial joins (`ST_Within`).
3. **Publishing Layer (GeoServer):** GeoServer connects to the PostGIS database and exposes the spatial layers via industry-standard Open Geospatial Consortium (OGC) web protocols (WMS and WFS).
4. **Application Layer (FastAPI & Leaflet/Chart.js):**
   * **FastAPI Backend:** Serves the frontend static files and acts as a secure backend-for-frontend (BFF) proxy for WFS requests.
   * **WebGIS Frontend:** An interactive Leaflet.js map displaying WMS tiles (polygons) and WFS features (points).
   * **Dashboard Frontend:** A data dashboard utilizing Chart.js to render analytical summaries queried from the database.

---

## 2. Data Sources & Acquisition

The platform leverages two primary spatial data sources:

### A. Official Municipal Boundaries (Stadtteile)
* **Source:** Landeshauptstadt Hannover (LHH) Open GeoData Portal.
* **Dataset:** *Statistische Gliederung* (specifically the **SKH5** dataset representing the 1:5,000 scale statistical boundaries).
* **Format:** ESRI Shapefile.
* **Coordinate Reference System (CRS):** `EPSG:25832` (ETRS89 / UTM zone 32N).
* **Content:** 51 distinct district (Stadtteil) polygons defining the administrative limits of Hannover, accompanied by their respective names (`STADTTLNAM`) and parent boroughs (`STADTBZNAM`).

### B. Point Assets (Schools and Bicycle Infrastructure)
* **Source:** OpenStreetMap (OSM).
* **Access Method:** Overpass API (a read-only API that serves custom queries of OSM data).
* **Format:** JSON response, converted programmatically to standard WGS84 GeoJSON.
* **Coordinate Reference System (CRS):** `EPSG:4326` (WGS84).
* **Content:** GPS coordinate points for all schools (`amenity=school`) and bicycle parking locations (`amenity=bicycle_parking`) within the municipal boundary of Hannover.

---

## 3. Geospatial Data Formats: GeoJSON, Shapefile, and Others

Geospatial data is stored in vector format (representing features using coordinates: points, lines, and polygons) or raster format (representing features as grids of pixels, e.g. the historical JPG maps in `SKH20_historisch`). 

### A. GeoJSON (JSON-based Vector Format)
GeoJSON is the native coordinate data type of web maps (like Leaflet or Mapbox). It is a human-readable text format structured as JSON.
* **Geometry Object:** Contains `type` (`Point`, `LineString`, `Polygon`, `MultiPolygon`) and `coordinates`.
* **Properties Object:** Contains flat key-value metadata (e.g. name, type, condition).
* **Example Structure:**
```json
{
  "type": "Feature",
  "properties": {
    "name": "Ahlem",
    "stadtbezirk": "Ahlem-Badenstedt-Davenstedt"
  },
  "geometry": {
    "type": "Polygon",
    "coordinates": [[[9.6667, 52.3923], [9.6670, 52.3919], ...]]
  }
}
```
* **Pros:** Native support in JavaScript; simple to parse.
* **Cons:** Verbose file size; inefficient for millions of records.

### B. Shapefile (ESRI Binaries)
The industry standard for legacy desktop GIS systems (like QGIS or ArcGIS). A "Shapefile" is not a single file, but a bundle of multiple files:
* `.shp` - Stores the geometry shapes.
* `.dbf` - Stores the attribute table in dBASE format.
* `.shx` - An index file linking geometries to attributes.
* `.prj` - Plain-text description of the Coordinate Reference System (CRS) using Well-Known Text (WKT).
* **Pros:** Fast indexing in desktop software; widely supported.
* **Cons:** Column names limited to 10 characters; no native support in web browsers.

### C. Other Formats & Ingestion Strategies
If you have data in other formats, here is how you can use them:
* **GPKG (GeoPackage):** The modern SQLite-based alternative to Shapefiles. To ingest, use Python's `fiona` or `geopandas` libraries, or convert it to GeoJSON using the GDAL command line utility: `ogr2ogr -f GeoJSON output.geojson input.gpkg`.
* **KML/KMZ (Google Earth Keyhole Markup Language):** XML-based format. Convert it using `ogr2ogr -f GeoJSON output.geojson input.kml` or parse it using the `fastkml` Python package.
* **CSV with XY Columns:** Text tables with latitude/longitude columns. You can parse them in python using the standard `csv` library and construct GeoJSON `Point` geometries on the fly using `[float(row['longitude']), float(row['latitude'])]`.

---

## 4. ETL Data Pipelines & Reprojection

Raw geographic data is rarely ready for web display. The ingestion pipeline solves two main challenges: **Sanitization** (cleaning errors) and **Reprojection** (aligning coordinates).

### The Coordinate Reference System (CRS) Challenge
Earth is a spheroid, but computer screens and distance measurements require flat planes. 
* **`EPSG:4326` (WGS84):** Represents locations using spherical coordinates (latitude and longitude in degrees). Standard Web maps (Leaflet) and GeoJSON require this. However, you cannot easily calculate distance in meters using degrees because degree distance varies by latitude.
* **`EPSG:25832` (ETRS89 / UTM Zone 32N):** A projected coordinate system mapping central Germany onto a flat cylinder. Coordinates are measured in meters (Easting and Northing). Essential for calculating areas (`area_km2`) and performing point-in-polygon checks in spatial databases.

### Ingestion Script 1: Shapefile Ingestion (`import_stadtteile.py`)
This script reads the binary Shapefiles using the `pyshp` library, converts the coordinates using `pyproj`, and exports clean GeoJSON:
1. **Reads Shape Records:** `shapefile.Reader(SHP_PATH)` reads shapes and attribute records together.
2. **Reprojection:** Creates a coordinate transformer from `EPSG:25832` to `EPSG:4326`. It recursively traverses the coordinates array of the shape and transforms them to degrees.
3. **Filtering:** Filters out empty sliver polygons (where the name attribute is empty).
4. **Output:** Writes a standard WGS84 GeoJSON collection to `data/raw/stadtteile.geojson`.

### Ingestion Script 2: OpenStreetMap Ingestion (`fetch_osm_data.py`)
This script queries the OSM Overpass API to get point geometries:
1. **Query Definition:** Formulates an Overpass QL query restricted to the Hannover city limit area (`de:amtlicher_gemeindeschluessel="03241001"`).
2. **Request:** Sends a URL-encoded HTTP request using standard `urllib.request` with a custom `User-Agent` header to prevent rate limits.
3. **Centroid Extraction:** Queries using `out center;`. If a school is mapped as a polygon (building footprint), the API automatically returns its center point.
4. **Mapping:** Maps tags (e.g. `amenity=school` to `asset_type=spielplatz` and `amenity=bicycle_parking` to `asset_type=fahrradabstellanlage`).
5. **Fallback:** Includes a random-generator backup fallback in case the Overpass servers are down, ensuring pipeline stability.

---

## 5. Database Management & Spatial SQL (PostGIS)

PostgreSQL is extended with PostGIS to add native support for spatial data types and operations.

### Schema Layering ("Medallion" Architecture)
The database structure is partitioned into schemas to manage data transformation lineage:

```
[ raw schema ] -------> [ staging schema ] -------> [ core schema ] -------> [ marts schema ]
(untouched ingest)      (repaired views)            (normalized tables)     (dashboard view)
```

1. **`raw` Schema:** Serves as the landing zone. Ingested GeoJSON strings are stored directly.
2. **`staging` Schema:** Consists of SQL views. It validates geometries on the fly using `ST_MakeValid(geom)` and filters out broken entries.
3. **`core` Schema:** Holds normalized tables (`core.district` and `core.asset`) containing typed columns, primary keys, and spatial index definitions.
4. **`marts` Schema:** Pre-aggregates metrics for business-level reads (dashboard queries).

### The Spatial Join (`ST_Within`)
The core spatial logic occurs in database SQL when populating `core.asset`. For every point asset, the database checks which district polygon contains it:

```sql
INSERT INTO core.asset (asset_type, name, condition, district_id, geom)
SELECT sa.asset_type, sa.name, sa.condition, d.district_id, sa.geom
FROM staging.urban_assets sa
LEFT JOIN core.district d ON ST_Within(sa.geom, d.geom);
```
* **`ST_Within(sa.geom, d.geom)`:** Returns `true` if point geometry `sa.geom` is inside polygon geometry `d.geom`.
* **Spatial Indexing:** A **GiST (Generalized Search Tree)** index is defined on `geom`. This divides the space into bounding box grids, allowing the spatial join to run in milliseconds instead of checking every point against every polygon boundary edge.

---

## 6. Containerization: Docker, Colima, and Ports

The GDI stack is containerized using Docker to guarantee that the database, OGC service, and python application work identical on all environments.

### The Port Configuration
In `docker-compose.yml`, three services are defined:

| Service | Container Name | Internal Port | External (Host) Port | Role |
| :--- | :--- | :--- | :--- | :--- |
| **`db`** | `udp_db` | `5432` | `5432` | PostGIS database |
| **`geoserver`** | `udp_geoserver` | `8080` | `8080` | OGC Web Services |
| **`app`** | `udp_app` | `8000` | `8001` | FastAPI & static frontend |

* **Port Mapping (Host:Container):** The `app` service is mapped to `"8001:8000"`. This maps port 8001 on the host machine to port 8000 inside the container. This was changed from `8000:8000` because the host machine already had another program listening on port 8000, which would prevent the container from starting.

### The Role of Colima
On macOS, Docker containers cannot run natively because containers require a Linux kernel. 
* **Colima** is a lightweight container runtime that spins up a minimal virtual machine (VM) running Linux.
* When you run `colima start`, it provisions this VM and mounts your host directory into it.
* When you execute `docker-compose up`, Colima forwards commands into the VM, runs the containers inside it, and forwards the ports (5432, 8080, 8001) back to `localhost` on your Mac.

---

## 7. Frontend Applications: WebGIS & Dashboard

Both frontends are built using plain, standard web technologies (HTML5, Vanilla CSS, and Client-side JavaScript) to ensure rapid rendering and compatibility.

### A. WebGIS Map Overlay (`webgis.html`)
The WebGIS uses **Leaflet.js** to display maps. It implements two distinct rendering methods:
1. **District Polygons (WMS - Web Map Service):**
   * **Method:** Leaflet requests the polygons from GeoServer using the WMS protocol:
     `http://localhost:8080/geoserver/udp/wms?layers=udp:district&format=image/png`
   * **How it works:** GeoServer reads the coordinates from `core.district`, renders the boundaries as a transparent PNG image, and returns the image. The browser does not receive coordinates; it only displays the image tile.
2. **Assets Markers (WFS - Web Feature Service Proxy):**
   * **Method:** Leaflet fetches coordinates directly as GeoJSON from the FastAPI endpoint:
     `fetch('/api/geo/assets')`
   * **How it works:** FastAPI queries GeoServer's WFS endpoint internally over the secure Docker network, receives the coordinate list, and proxy-returns it. Leaflet receives the raw coordinates and dynamically draws SVG circle markers on the client side, allowing you to click them to see details.
3. **GetFeatureInfo (Identify):**
   When a user clicks on the map, Leaflet sends the pixel coordinate of the click to GeoServer (`request=GetFeatureInfo`). GeoServer checks which district polygon intersects that pixel, queries the database, and returns the district name to be displayed at the bottom of the map.

### B. Dashboard (`dashboard.html`)
The dashboard visualizes metrics using **Chart.js** (v4 UMD, served locally from `static/chart.umd.min.js` to enable offline loading):
1. **Data Ingestion:** An async `load()` function requests `/api/districts/summary` and `/api/assets/by-type` concurrently using `Promise.all`.
2. **Cards:** Standard DOM manipulation (`document.getElementById('cards').innerHTML`) displays high-level metrics (e.g. total district area, asset count).
3. **Bar Chart:** Renders assets per district, listing district names as labels.
4. **Doughnut Chart:** Displays the proportion of assets by type (e.g. Playgrounds vs. Bicycle Parking).
5. **Data Table:** Appends rows to `#districtTable tbody` dynamically by mapping the API payload to HTML string rows.

---

## 8. Next Steps & Professional Recommendations

To move this prototype into a production-grade infrastructure, consider implementing the following:

1. **Security & Authentication:**
   * **GeoServer:** Secure the REST API by changing the default credentials (`admin` / `geoserver`).
   * **API Layer:** Restrict access to database endpoints using OAuth2 or API keys.
2. **Caching:**
   * WFS requests fetch raw coordinates, which is slow for large datasets. Implement redis caching on the FastAPI proxy (`/api/geo/assets`) or pre-render assets into static Vector Tiles (MVT) in GeoServer.
3. **Spatial SQL Optimization:**
   * Convert the staging views to materialized views or trigger-based updates to avoid evaluating `ST_MakeValid` and boundaries during live queries.
4. **Pipeline Automation:**
   * Incorporate **dbt (data build tool)** to manage the PostGIS database transformations (raw → staging → core → marts) automatically via configuration files instead of manual SQL strings in Python.
