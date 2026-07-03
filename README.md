# Urban Data Platform & GDI Architecture Prototype

A working, minimal implementation of what your CV bullet describes: a
municipal geodata infrastructure (GDI) with PostGIS storage, QGIS
connectivity, OGC web services, a WebGIS, and dashboard-ready data
products — containerized end to end.

## Architecture

```mermaid
flowchart LR
    subgraph Import["1. Datenimport"]
        GJ[GeoJSON<br/>Stadtteile + Assets]
    end
    subgraph DB["PostGIS (docker: db)"]
        RAW[(raw.*)]
        STG[[staging.* views<br/>ST_MakeValid, filters]]
        CORE[(core.*<br/>typed, spatial join)]
        MARTS[(marts.district_summary<br/>materialized view)]
    end
    subgraph Serve["3. Bereitstellung"]
        GS[GeoServer<br/>WMS + WFS]
        API[FastAPI<br/>dashboard API + WFS proxy]
    end
    subgraph Consume["4. Anwendungen"]
        QGIS[QGIS<br/>direct PostGIS connection]
        WEBGIS[WebGIS<br/>Leaflet]
        DASH[Dashboard<br/>Chart.js]
    end

    GJ -->|etl/load_data.py| RAW
    RAW --> STG
    STG -->|"ST_Within spatial join"| CORE
    CORE -->|REFRESH MATERIALIZED VIEW| MARTS
    CORE --> GS
    MARTS --> GS
    MARTS --> API
    DB -.direct SQL.-> QGIS
    GS -->|WMS tiles| WEBGIS
    GS -->|WFS via proxy| API
    API --> WEBGIS
    API --> DASH
```

Three containers, three architectural layers:

| Container   | Role                                            | Matches CV bullet                              |
|-------------|--------------------------------------------------|-------------------------------------------------|
| `db`        | PostGIS: storage + spatial SQL engine            | "PostGIS-basierter Datenhaltung"                 |
| `geoserver` | Publishes tables/views as OGC WMS/WFS            | "OGC-Diensten"                                   |
| `app`       | FastAPI: dashboard API + WebGIS + WFS proxy      | "WebGIS-Nutzung", "dashboardfähige Datenprodukte"|

QGIS connects **directly to `db`** on `localhost:5432` — no extra layer
needed, that's the point of exposing PostGIS.

## Quickstart

```bash
cd urban-data-platform

# 1. Start the stack
docker compose up -d --build

# 2. Generate synthetic Hannover-like sample data (safe to rerun)
python -m venv .venv && source .venv/bin/activate   # or use your own env
pip install psycopg2-binary requests
python etl/generate_sample_data.py

# 3. Run the ETL: raw -> staging(validation) -> core(spatial join) -> marts
python etl/load_data.py --source sample

# 4. Publish core/marts tables as OGC WMS/WFS layers in GeoServer
python geoserver/publish_layers.py
```

Then open:
- **Dashboard**: http://localhost:8000/dashboard
- **WebGIS**: http://localhost:8000/webgis
- **GeoServer admin** (user `admin` / pass `geoserver`): http://localhost:8080/geoserver
- **QGIS**: `Layer > Add Layer > Add PostGIS Layer`, connect to `localhost:5432`, db `urbandata`, user `udp` / pass `udp_pw`

## Swapping in real Hannover data

Some datasets on opengeodata-hannover.de are only offered as rendered
map images (JPG + JPGW world file) — that's raster, not usable here.
Two reliable **vector** sources instead:

**District polygons (real Hannover Shapefile):**
1. hannover.de → *Geoinformation* → *Open GeoData* → *Themenkarten und
   statistische Gliederung* → **Statistische Gliederung SKH5** →
   download "... als Shape-Datei" (~2 MB, `.shp` + `.dbf` + `.shx` + `.prj`).
2. Check the `.prj` file / product description for its CRS — German
   municipal shapefiles are usually EPSG:25832, sometimes older
   EPSG:31467.
3. Convert it (pure Python, no GDAL needed):
   ```bash
   pip install -r requirements-tools.txt
   python etl/convert_shapefile_to_geojson.py --shp path/to/file.shp --list-fields
   python etl/convert_shapefile_to_geojson.py --shp path/to/file.shp \
       --name-field <field from above> --bezirk-field <field from above> \
       --out data/raw/stadtteile.geojson --source-epsg 25832
   ```

**Point assets (playgrounds, trees, charging stations — via OSM):**
Per-object municipal layers are frequently raster too. OpenStreetMap
is a free, always-vector alternative for exactly this kind of data:
```bash
python etl/fetch_osm_assets.py
```
This queries the Overpass API for Hannover and writes
`data/raw/urban_assets.geojson` directly in the expected schema
(already WGS84/EPSG:4326).

**Then load everything, matching the CRS you used above:**
```bash
python etl/load_data.py --source raw --source-epsg 25832
```
`--source-epsg` tells the ETL what CRS the *input* GeoJSON is in before
it reprojects to EPSG:25832 for storage — use `4326` for OSM data,
whatever you passed to the shapefile converter for the district data.
(If your two files are in different CRSs, run `load_data.py` isn't
set up for mixed per-file CRS in one pass — simplest fix: reproject
both to the same CRS at conversion time, or ask and I'll extend the
script to accept per-table CRS.)

No changes to the validation/core/marts SQL are needed either way —
that's the whole point of the schema layering.

## What's actually happening under the hood

**PostGIS & spatial SQL.** PostGIS adds a `geometry` type and spatial
index (GiST) to Postgres, plus functions like `ST_Within` (is point A
inside polygon B?), `ST_MakeValid` (repair broken polygons — common in
real open-data exports), and `ST_Area`. The core.asset population step
(`etl/load_data.py`, step 3) runs a genuine **spatial join**: for every
asset point, it asks the database which district polygon contains it —
entirely in SQL, no Python geometry libraries involved.

**Schema layering (raw → staging → core → marts).** This mirrors how
real data platforms are built (dbt's "medallion architecture" is the
same idea). `raw` is untouched import; `staging` are SQL views doing
validation/repair; `core` is the typed, keyed, spatially-joined truth;
`marts` is pre-aggregated for fast dashboard reads. Anyone auditing
the pipeline can read the SQL in each layer and see exactly what
transformation happened where.

**OGC WMS vs WFS.** GeoServer exposes the same table two ways:
**WMS** renders the geometry server-side and sends back a map *image*
(fast, but you can't click individual features client-side beyond
GetFeatureInfo). **WFS** sends back the actual *feature geometries* as
GeoJSON, so the browser can style, filter, and interact with each
object. `webgis.html` uses both: WMS for the district polygons
(background layer), WFS for the asset points (interactive markers).

**Why a proxy for WFS instead of calling GeoServer directly from the
browser?** Cross-origin requests from `localhost:8000` (the app) to
`localhost:8080` (GeoServer) hit CORS restrictions for JS `fetch()`
(image tiles via WMS are exempt — `<img>` tags don't trigger CORS).
`/api/geo/assets` in `main.py` fetches server-side over the internal
Docker network and hands the browser JSON from its own origin. This
"backend for frontend" pattern is standard in production geo-stacks.

**Containerization.** Each piece (database, OGC server, application)
is a separate, independently restartable/replaceable container,
networked via `docker-compose.yml`. This is what makes "technische
Alternativen für ... containerisierte Bereitstellung" concrete — see
`docs/architecture-decisions.md` for the actual alternatives
considered and why.

## Troubleshooting

- **GeoServer needs ~30-60s to boot** the first time. `publish_layers.py`
  polls and waits for it automatically.
- **WFS GetFeatureInfo returns nothing on click**: WMS 1.3.0 uses
  lat/lon axis order for EPSG:4326 per spec, but GeoServer's handling
  varies by version/config — if clicks don't return the expected
  district, try swapping the bbox coordinate order in `webgis.html`.
- **Assets don't appear on the map**: check `docker compose logs app`
  and confirm `/api/geo/assets` returns GeoJSON directly in your
  browser first.

## Talking about this in interviews

You can honestly describe: schema-layered data validation pipelines,
spatial joins in SQL, the WMS/WFS distinction and when to use each,
CORS/proxy patterns for geo-services, and a documented alternatives
comparison (below) — all backed by a repo you can walk through, not
just a CV bullet.
