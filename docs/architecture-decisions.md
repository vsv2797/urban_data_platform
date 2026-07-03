# Architecture Decisions — Technical Alternatives Considered

Short ADR-style notes. This is the artifact behind the CV line
"Bewertete technische Alternativen ... als nachvollziehbare
Entscheidungsgrundlage für kommunale GeoIT-Workflows."

## 1. Spatial data storage

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **PostGIS** (chosen) | Full spatial SQL (joins, validation, aggregation in-database); mature; the de-facto standard behind GeoServer, QGIS, most municipal GDIs | Needs a running Postgres server; steeper setup than a flat file | **Chosen** — spatial joins and validation logic belong in the database, not scattered across application code |
| GeoJSON/Shapefiles on disk | Zero setup, easy to version with git | No spatial indexing, no concurrent multi-user access, no SQL-level validation or joins, doesn't scale past a few thousand features | Rejected for anything beyond a one-off script |
| SpatiaLite | Serverless, single-file, good for offline/embedded (e.g. QGIS plugins) | No client/server multi-user access, weaker tooling ecosystem than PostGIS | Rejected — a *platform* implies shared, concurrent access |
| Managed cloud spatial DB (e.g. AWS RDS PostGIS, Azure) | No ops burden, easy scaling | Cost, vendor lock-in, less relevant for a prototype/portfolio piece | Noted as the production path, not needed here |

## 2. OGC service layer

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **GeoServer** (chosen) | Industry standard in German municipal GDIs (INSPIRE-compliant out of the box); full WMS/WFS/WCS; REST API for automation; SLD styling | Java, heavier resource footprint, slower cold start | **Chosen** — matches what target employers (TRE Altamira, GAF, municipal GeoIT) actually run |
| MapServer | Lighter weight, fast | Config via text files is less REST-automatable; smaller ecosystem for REST-driven publishing | Rejected for this prototype — REST-API automation was a goal |
| pygeoapi | Modern, Python-native, OGC API - Features (the newer REST/JSON successor to WFS) | Less mature WMS support, smaller adoption in German public-sector GDIs today | Worth prototyping separately if targeting OGC API - Features specifically |
| Serve straight from the app (no OGC layer) | Simplest, fewest moving parts | Not interoperable — the entire point of "OGC-Diensten" on the CV is that a QGIS/ArcGIS/any-client user elsewhere can consume the data without custom integration code | Rejected — defeats the purpose of a GDI |

## 3. WebGIS front end

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **Leaflet** (chosen) | Lightweight, huge plugin ecosystem, simplest API for WMS/WFS consumption, no build step needed | Less suited to very large vector datasets or 3D | **Chosen** — right-sized for a prototype; add complexity only if the data volume needs it |
| OpenLayers | More powerful (native WFS-T editing, more projections), the classic choice in enterprise GIS | Steeper learning curve, more boilerplate for a simple map | Reasonable alternative; would reconsider if editing (WFS-T) becomes a requirement |
| MapLibre GL | Best performance for large vector tilesets, modern styling | Vector-tile-first design doesn't map as directly onto a WMS/WFS-serving GeoServer setup | Rejected for this scope; strong option if migrating to vector tiles later |

## 4. Deployment / containerization

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **Docker Compose, 3 services** (chosen) | Reproducible, one command to stand up the whole stack, mirrors how this would actually be deployed (each service independently scalable/replaceable) | Not production-grade orchestration (no auto-restart policies beyond basic, no secrets management) | **Chosen** — correct fidelity level for a prototype/portfolio project |
| Bare-metal / manually installed services | No container overhead | Not reproducible, "works on my machine", painful to hand off or redeploy | Rejected |
| Kubernetes | Production-grade scaling/orchestration | Massive overkill for a single-user prototype; adds complexity without benefit at this scale | Noted as the natural next step for a real municipal deployment, not needed here |

## Data pipeline pattern

Chose a **raw → staging → core → marts** schema layering (see
`db/init/*.sql`) over a single flat "just load and go" table, because:
- Validation logic (`ST_MakeValid`, bounding-box sanity checks) is
  visible and auditable as SQL views, not buried in a script.
- `core` gives GeoServer/QGIS a stable, typed, foreign-keyed layer to
  consume, independent of whatever the raw import looked like.
- `marts` isolates the expensive spatial-join aggregation into a
  materialized view that's refreshed on demand, so the dashboard never
  pays that cost at request time.

This is the same pattern (not the same tooling) as dbt's "medallion
architecture," applied to geospatial data.
