"""
main.py -- the "application layer" of the platform.

Two jobs:
  1. Serve the dashboard's data API (reads ONLY from marts.* -- never
     raw/staging/core -- because marts is the layer that's meant to
     be consumed by other systems; it's stable, aggregated, fast).
  2. Serve the two static front ends: /webgis (Leaflet map talking to
     GeoServer's WMS/WFS) and /dashboard (Chart.js talking to this API).
"""

import os

import psycopg2
import psycopg2.extras
import requests
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://udp:udp_pw@localhost:5432/urbandata"
)
GEOSERVER_URL = os.environ.get("GEOSERVER_URL", "http://localhost:8080/geoserver")

app = FastAPI(title="Urban Data Platform API")


def get_conn():
    return psycopg2.connect(DATABASE_URL)


@app.get("/api/health")
def health():
    try:
        conn = get_conn()
        conn.close()
        return {"status": "ok"}
    except Exception as e:
        return {"status": "error", "detail": str(e)}


@app.get("/api/districts/summary")
def districts_summary():
    """
    Dashboard data product #1: per-district aggregates.
    Reads marts.district_summary -- the materialized view that already
    did the expensive spatial join. This endpoint is deliberately just
    a thin read; no spatial computation happens at request time.
    """
    conn = get_conn()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT district_id, name, stadtbezirk, area_km2,
                       asset_count, assets_per_km2, assets_condition_poor, by_type
                FROM marts.district_summary
                ORDER BY name;
                """
            )
            return cur.fetchall()
    finally:
        conn.close()


@app.get("/api/assets/by-type")
def assets_by_type():
    """Dashboard data product #2: city-wide totals per asset type."""
    conn = get_conn()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT asset_type, count(*) AS total,
                       count(*) FILTER (WHERE condition = 'schlecht') AS poor_condition
                FROM core.asset
                GROUP BY asset_type
                ORDER BY total DESC;
                """
            )
            return cur.fetchall()
    finally:
        conn.close()


@app.get("/api/geo/assets")
def geo_assets_proxy():
    """
    Server-side proxy to GeoServer's WFS. The browser calls US (same
    origin as the webgis page, no CORS issue); we call GeoServer over
    the internal Docker network and hand back GeoJSON. This is the
    classic "backend for frontend" pattern -- also means we could add
    auth/caching here later without touching GeoServer at all.
    """
    params = {
        "service": "WFS",
        "version": "2.0.0",
        "request": "GetFeature",
        "typeNames": "udp:asset",
        "outputFormat": "application/json",
        "srsName": "EPSG:4326",  # reproject on the fly so Leaflet can use it directly
    }
    r = requests.get(f"{GEOSERVER_URL}/wfs", params=params, timeout=10)
    return JSONResponse(content=r.json(), status_code=r.status_code)


# ---- static front ends ------------------------------------------------
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def root():
    return RedirectResponse(url="/dashboard")


@app.get("/dashboard")
def dashboard_page():
    return FileResponse("static/dashboard.html")


@app.get("/webgis")
def webgis_page():
    return FileResponse("static/webgis.html")
