-- ============================================================
-- 03_staging_views.sql
-- Staging = validation layer. Implemented as VIEWS (not tables):
-- they always reflect the current state of raw.*, and the
-- validation logic is visible/auditable as plain SQL.
-- ============================================================

CREATE OR REPLACE VIEW staging.stadtteile AS
SELECT
    gid,
    trim(name)                                    AS name,
    trim(stadtbezirk)                              AS stadtbezirk,
    -- ST_MakeValid repairs self-intersecting / malformed polygons
    -- (a very common issue in real open-data exports).
    -- ST_Multi ensures every row is a MultiPolygon, not a mix of
    -- Polygon/MultiPolygon, which breaks downstream unions.
    ST_Multi(ST_MakeValid(geom))                   AS geom,
    ST_IsValid(geom)                               AS was_valid_on_import
FROM raw.stadtteile
WHERE name IS NOT NULL
  AND geom IS NOT NULL;

CREATE OR REPLACE VIEW staging.urban_assets AS
SELECT
    gid,
    lower(trim(asset_type))                        AS asset_type,
    trim(name)                                      AS name,
    lower(trim(condition))                          AS condition,
    ST_MakeValid(geom)                              AS geom
FROM raw.urban_assets
WHERE geom IS NOT NULL
  -- Hannover's bounding box in EPSG:25832 -- drops obviously
  -- mis-geocoded points (e.g. lon/lat swapped, null island).
  AND ST_X(geom) BETWEEN 540000 AND 570000
  AND ST_Y(geom) BETWEEN 5790000 AND 5820000;
