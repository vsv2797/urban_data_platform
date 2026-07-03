-- ============================================================
-- 05_marts.sql
-- Marts = "dashboardfähige Datenprodukte": pre-aggregated,
-- fast-to-query tables that both GeoServer (map) and the FastAPI
-- dashboard (charts) read from. A MATERIALIZED VIEW because the
-- underlying spatial join (ST_Within over every asset) is
-- moderately expensive -- we compute it once, not on every
-- dashboard page load. REFRESH MATERIALIZED VIEW re-runs it
-- after new data lands (etl/load_data.py does this at the end).
-- ============================================================

CREATE MATERIALIZED VIEW IF NOT EXISTS marts.district_summary AS
SELECT
    d.district_id,
    d.name,
    d.stadtbezirk,
    d.area_km2,
    count(a.asset_id)                                              AS asset_count,
    round(count(a.asset_id) / NULLIF(d.area_km2, 0), 2)            AS assets_per_km2,
    count(a.asset_id) FILTER (WHERE a.condition = 'schlecht')      AS assets_condition_poor,
    jsonb_object_agg(
        COALESCE(a.asset_type, 'none'), type_counts.n
    ) FILTER (WHERE a.asset_type IS NOT NULL)                      AS by_type,
    d.geom
FROM core.district d
LEFT JOIN core.asset a ON a.district_id = d.district_id
LEFT JOIN LATERAL (
    SELECT count(*) AS n
    FROM core.asset a2
    WHERE a2.district_id = d.district_id AND a2.asset_type = a.asset_type
) type_counts ON true
GROUP BY d.district_id, d.name, d.stadtbezirk, d.area_km2, d.geom;

CREATE UNIQUE INDEX IF NOT EXISTS idx_marts_district_summary_id
    ON marts.district_summary (district_id);
CREATE INDEX IF NOT EXISTS idx_marts_district_summary_geom
    ON marts.district_summary USING GIST (geom);
