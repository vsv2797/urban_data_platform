"""
publish_layers.py

GeoServer's normal workflow is done by clicking through its web admin UI.
This script does the same thing via GeoServer's REST API instead, so the
whole "publish as OGC services" step is reproducible and scriptable
(the CV bullet "OGC-Diensten" comes alive here: after this runs, the
data is available as both WMS -- rendered map tiles -- and WFS --
raw features you can query/filter -- over HTTP).

Usage (run from your host, after `docker compose up`):
    pip install requests
    python geoserver/publish_layers.py
"""

import time
import requests
from requests.auth import HTTPBasicAuth

GEOSERVER = "http://localhost:8080/geoserver/rest"
AUTH = HTTPBasicAuth("admin", "geoserver")
HEADERS = {"Content-Type": "application/json"}

WORKSPACE = "udp"
DATASTORE = "urbandata_postgis"

# Layers to publish: (schema.table, srid)
LAYERS = [
    ("core.district", 25832),
    ("core.asset", 25832),
    ("marts.district_summary", 25832),
]


def wait_for_geoserver():
    print("Waiting for GeoServer to be ready ...")
    for _ in range(60):
        try:
            r = requests.get(f"{GEOSERVER}/about/version.json", auth=AUTH, timeout=3)
            if r.status_code == 200:
                print("GeoServer is up.")
                return
        except requests.exceptions.ConnectionError:
            pass
        time.sleep(3)
    raise RuntimeError("GeoServer did not become ready in time.")


def ensure_workspace():
    r = requests.get(f"{GEOSERVER}/workspaces/{WORKSPACE}.json", auth=AUTH)
    if r.status_code == 200:
        print(f"Workspace '{WORKSPACE}' already exists.")
        return
    body = {"workspace": {"name": WORKSPACE}}
    r = requests.post(f"{GEOSERVER}/workspaces", json=body, auth=AUTH, headers=HEADERS)
    r.raise_for_status()
    print(f"Created workspace '{WORKSPACE}'.")


def ensure_datastore():
    r = requests.get(
        f"{GEOSERVER}/workspaces/{WORKSPACE}/datastores/{DATASTORE}.json", auth=AUTH
    )
    if r.status_code == 200:
        print(f"Datastore '{DATASTORE}' already exists.")
        return
    body = {
        "dataStore": {
            "name": DATASTORE,
            "connectionParameters": {
                "entry": [
                    {"@key": "host", "$": "db"},          # docker-compose service name
                    {"@key": "port", "$": "5432"},
                    {"@key": "database", "$": "urbandata"},
                    {"@key": "user", "$": "geoserver_ro"},
                    {"@key": "passwd", "$": "geoserver_ro_pw"},
                    {"@key": "dbtype", "$": "postgis"},
                    {"@key": "schema", "$": "public"},
                    {"@key": "Expose primary keys", "$": "true"},
                ]
            },
        }
    }
    r = requests.post(
        f"{GEOSERVER}/workspaces/{WORKSPACE}/datastores",
        json=body, auth=AUTH, headers=HEADERS,
    )
    r.raise_for_status()
    print(f"Created PostGIS datastore '{DATASTORE}'.")


def publish_layer(table: str, srid: int):
    schema, name = table.split(".")
    # Our tables/views all live in non-"public" schemas (core, marts), so
    # we publish each one as a GeoServer "SQL view" layer -- this is also
    # the standard way to publish anything more complex than a raw table
    # (e.g. filtered subsets, joins) without touching the database.
    body = {
        "featureType": {
            "name": name,
            "nativeName": name,
            "title": table,
            "srs": f"EPSG:{srid}",
            "metadata": {
                "entry": [
                    {
                        "@key": "JDBC_VIRTUAL_TABLE",
                        "virtualTable": {
                            "name": name,
                            "sql": f"SELECT * FROM {schema}.{name}",
                            "geometry": {"name": "geom", "type": "Geometry", "srid": srid},
                        },
                    }
                ]
            },
        }
    }

    r = requests.post(
        f"{GEOSERVER}/workspaces/{WORKSPACE}/datastores/{DATASTORE}/featuretypes",
        json=body, auth=AUTH, headers=HEADERS,
    )
    if r.status_code in (200, 201):
        print(f"Published layer: {WORKSPACE}:{name}  (from {table})")
    elif r.status_code == 500 and "already exists" in r.text.lower():
        print(f"Layer '{name}' already published.")
    else:
        print(f"WARNING: failed to publish {table}: {r.status_code} {r.text[:300]}")


if __name__ == "__main__":
    wait_for_geoserver()
    ensure_workspace()
    ensure_datastore()
    for table, srid in LAYERS:
        publish_layer(table, srid)

    print("\nDone. Try these in your browser:")
    print(f"  WMS capabilities: http://localhost:8080/geoserver/{WORKSPACE}/wms?service=WMS&version=1.3.0&request=GetCapabilities")
    print(f"  WFS capabilities: http://localhost:8080/geoserver/{WORKSPACE}/wfs?service=WFS&version=2.0.0&request=GetCapabilities")
    print(f"  Layer preview:    http://localhost:8080/geoserver/web/wicket/bookmarkable/org.geoserver.web.demo.MapPreviewPage")
