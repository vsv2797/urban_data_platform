-- ============================================================
-- 01_extensions_schemas.sql
-- Runs automatically the first time the "db" container starts.
-- ============================================================

-- PostGIS = PostgreSQL + spatial data types (geometry/geography)
-- + spatial indexing (GiST) + ~1000 spatial SQL functions (ST_*).
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;

-- ------------------------------------------------------------
-- Schema layering ("medallion" pattern, common in geo-data platforms):
--
--   raw     -> exactly what was imported, untouched, may contain errors
--   staging -> validated / repaired geometries, deduplicated, still 1:1 with raw
--   core    -> typed, normalized, business-modeled tables (the "truth")
--   marts   -> pre-aggregated, dashboard/analysis-ready data products
--
-- This separation is why you can say on your CV "Modellierte zentrale
-- Geodatenflüsse von Datenimport, Validierung ... bis zur Bereitstellung":
-- each schema IS one stage of that pipeline.
-- ------------------------------------------------------------
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS marts;

-- A role GeoServer will use with read-only access to core+marts
-- (least-privilege: your publishing layer should never be able to write).
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'geoserver_ro') THEN
    CREATE ROLE geoserver_ro LOGIN PASSWORD 'geoserver_ro_pw';
  END IF;
END
$$;

GRANT USAGE ON SCHEMA core, marts TO geoserver_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA core GRANT SELECT ON TABLES TO geoserver_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA marts GRANT SELECT ON TABLES TO geoserver_ro;
