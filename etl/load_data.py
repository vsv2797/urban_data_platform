"""
load_data.py -- the full data flow described on the CV, as runnable code:

    Datenimport -> Validierung -> Spatial-SQL-Verarbeitung -> Bereitstellung

Deliberately uses psycopg2 + PostGIS SQL functions directly (no
GDAL/geopandas) so every transformation is visible as plain SQL you can
read, and the Docker image stays small.

Usage (run from your host, with the stack already up):
    pip install psycopg2-binary
    python etl/load_data.py --source sample     # synthetic Hannover-like data
    python etl/load_data.py --source raw        # your real downloaded data
"""

import argparse
import json
from pathlib import Path

import psycopg2
import psycopg2.extras

DB_DSN = "postgresql://udp:udp_pw@localhost:5432/urbandata"
BASE_DIR = Path(__file__).resolve().parent.parent


# ------------------------------------------------------------------
# STEP 1: DATENIMPORT -- raw GeoJSON -> raw.* tables, no cleaning.
# ST_GeomFromGeoJSON parses the geometry; ST_SetSRID tags it with
# whatever CRS the SOURCE file is actually in (source_epsg -- GeoJSON
# is technically supposed to always be WGS84/4326, but real municipal
# exports converted from Shapefiles are very often left in the
# original projected CRS, e.g. 25832). ST_Transform then reprojects
# to EPSG:25832 so everything downstream is consistently in metres.
# ------------------------------------------------------------------
def load_raw(cur, source: str, source_epsg: int):
    data_dir = BASE_DIR / "data" / source

    stadtteile_path = data_dir / "stadtteile.geojson"
    assets_path = data_dir / "urban_assets.geojson"
    if not stadtteile_path.exists() or not assets_path.exists():
        raise FileNotFoundError(
            f"Expected {stadtteile_path} and {assets_path}. "
            f"Run generate_sample_data.py first, or place your real "
            f"downloads in data/raw/."
        )

    cur.execute("TRUNCATE raw.stadtteile RESTART IDENTITY CASCADE;")
    cur.execute("TRUNCATE raw.urban_assets RESTART IDENTITY CASCADE;")

    stadtteile = json.loads(stadtteile_path.read_text())
    rows = [
        (
            f["properties"].get("name"),
            f["properties"].get("stadtbezirk"),
            stadtteile_path.name,
            json.dumps(f["geometry"]),
        )
        for f in stadtteile["features"]
    ]
    psycopg2.extras.execute_values(
        cur,
        """
        INSERT INTO raw.stadtteile (name, stadtbezirk, source_file, geom)
        VALUES %s
        """,
        rows,
        template=(
            f"(%s, %s, %s, ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), {source_epsg}), 25832))"
        ),
    )
    print(f"  raw.stadtteile: {len(rows)} rows loaded")

    assets = json.loads(assets_path.read_text())
    rows = [
        (
            f["properties"].get("asset_type"),
            f["properties"].get("name"),
            f["properties"].get("condition"),
            assets_path.name,
            json.dumps(f["geometry"]),
        )
        for f in assets["features"]
    ]
    psycopg2.extras.execute_values(
        cur,
        """
        INSERT INTO raw.urban_assets (asset_type, name, condition, source_file, geom)
        VALUES %s
        """,
        rows,
        template=(
            f"(%s, %s, %s, %s, ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), {source_epsg}), 25832))"
        ),
    )
    print(f"  raw.urban_assets: {len(rows)} rows loaded")


# ------------------------------------------------------------------
# STEP 2: VALIDIERUNG -- happens automatically via staging.* VIEWS
# (see db/init/03_staging_views.sql: ST_MakeValid, ST_IsValid,
# bounding-box sanity filter). Nothing to run here -- the views are
# just queried live in step 3.
# ------------------------------------------------------------------


# ------------------------------------------------------------------
# STEP 3: SPATIAL-SQL-VERARBEITUNG -- staging -> core.
# The interesting line is the LEFT JOIN ... ST_Within: a genuine
# spatial join that assigns each asset point to the district polygon
# that contains it, entirely inside the database.
# ------------------------------------------------------------------
def populate_core(cur):
    cur.execute(
        """
        INSERT INTO core.district (name, stadtbezirk, area_km2, geom)
        SELECT name, stadtbezirk, round((ST_Area(geom) / 1000000.0)::numeric, 4), geom
        FROM staging.stadtteile
        ON CONFLICT (name) DO UPDATE
          SET stadtbezirk = EXCLUDED.stadtbezirk,
              area_km2    = EXCLUDED.area_km2,
              geom        = EXCLUDED.geom;
        """
    )
    cur.execute("TRUNCATE core.asset RESTART IDENTITY;")
    cur.execute(
        """
        INSERT INTO core.asset (asset_type, name, condition, district_id, geom)
        SELECT sa.asset_type, sa.name, sa.condition, d.district_id, sa.geom
        FROM staging.urban_assets sa
        LEFT JOIN core.district d ON ST_Within(sa.geom, d.geom);
        """
    )
    cur.execute("SELECT count(*) FROM core.district;")
    n_districts = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM core.asset;")
    n_assets = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM core.asset WHERE district_id IS NULL;")
    n_unassigned = cur.fetchone()[0]
    print(f"  core.district: {n_districts} rows")
    print(f"  core.asset: {n_assets} rows ({n_unassigned} outside any district)")


# ------------------------------------------------------------------
# STEP 4: BEREITSTELLUNG -- refresh the dashboard-ready mart.
# ------------------------------------------------------------------
def refresh_marts(cur):
    cur.execute("REFRESH MATERIALIZED VIEW marts.district_summary;")
    print("  marts.district_summary refreshed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=["sample", "raw"], default="sample")
    parser.add_argument(
        "--source-epsg", type=int, default=4326,
        help="CRS of the input GeoJSON files. Use 4326 for the bundled sample "
             "data and most OSM exports. If you converted a German municipal "
             "Shapefile with convert_shapefile_to_geojson.py, pass whatever "
             "--source-epsg you used there (commonly 25832).",
    )
    args = parser.parse_args()

    conn = psycopg2.connect(DB_DSN)
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            print(f"[1/4] Loading raw data (source={args.source}, epsg={args.source_epsg}) ...")
            load_raw(cur, args.source, args.source_epsg)

            print("[2/4] Validation is handled by staging.* views (no action needed).")

            print("[3/4] Populating core.* via spatial join ...")
            populate_core(cur)

            print("[4/4] Refreshing marts.district_summary ...")
            refresh_marts(cur)
        conn.commit()
        print("Done.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
