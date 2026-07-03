-- ============================================================
-- 02_raw_tables.sql
-- Raw landing tables. ETL (etl/load_data.py) loads GeoJSON into
-- these unchanged -- no cleaning here, that's staging's job.
--
-- CRS: EPSG:25832 (ETRS89 / UTM zone 32N) is the standard projected
-- CRS for Lower Saxony / Hannover -- distances and areas in metres,
-- which is what you want for spatial SQL (ST_Area, ST_Distance,
-- buffers) instead of degrees.
-- ============================================================

CREATE TABLE IF NOT EXISTS raw.stadtteile (
    gid          SERIAL PRIMARY KEY,
    name         TEXT,
    stadtbezirk  TEXT,
    source_file  TEXT,
    loaded_at    TIMESTAMPTZ DEFAULT now(),
    geom         GEOMETRY(MultiPolygon, 25832)
);

CREATE TABLE IF NOT EXISTS raw.urban_assets (
    gid          SERIAL PRIMARY KEY,
    asset_type   TEXT,          -- e.g. 'spielplatz', 'baum', 'ladesaeule'
    name         TEXT,
    condition    TEXT,          -- e.g. 'gut', 'mittel', 'schlecht'
    source_file  TEXT,
    loaded_at    TIMESTAMPTZ DEFAULT now(),
    geom         GEOMETRY(Point, 25832)
);

-- Spatial index: without this, any ST_Intersects / spatial join
-- does a full table scan of geometries. With it, Postgres can use
-- the bounding-box tree (GiST) to skip irrelevant rows first.
CREATE INDEX IF NOT EXISTS idx_raw_stadtteile_geom ON raw.stadtteile USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_raw_assets_geom ON raw.urban_assets USING GIST (geom);
