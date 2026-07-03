-- ============================================================
-- 04_core_tables.sql
-- Core = the modeled business layer. Real tables (not views) so
-- we can add primary/foreign keys, constraints and stable IDs
-- that GeoServer layers and the dashboard API can rely on.
-- Populated by etl/load_data.py from staging.* (see that file).
-- ============================================================

CREATE TABLE IF NOT EXISTS core.district (
    district_id  SERIAL PRIMARY KEY,
    name         TEXT UNIQUE NOT NULL,
    stadtbezirk  TEXT,
    area_km2     NUMERIC(10,4),
    geom         GEOMETRY(MultiPolygon, 25832) NOT NULL
);

CREATE TABLE IF NOT EXISTS core.asset (
    asset_id     SERIAL PRIMARY KEY,
    asset_type   TEXT NOT NULL,
    name         TEXT,
    condition    TEXT CHECK (condition IN ('gut','mittel','schlecht') OR condition IS NULL),
    district_id  INTEGER REFERENCES core.district(district_id),
    geom         GEOMETRY(Point, 25832) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_core_district_geom ON core.district USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_core_asset_geom ON core.asset USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_core_asset_district ON core.asset (district_id);
