# PostgreSQL + PostGIS Schema Notes

- `sql/schema_postgres.sql` auto-runs via `/docker-entrypoint-initdb.d/01_schema.sql` when the `postgres` container starts in `docker-compose.yml`.
- `telemetry_events` uses declarative monthly `RANGE` partitioning (`event_ts`) with a `DEFAULT` partition so high-volume smart-meter writes stay fast and old months can be detached cleanly.
- `incidents.dedup_key` enforces database-level deduplication against concurrent worker retries.
- `network_nodes.location` and `network_edges.geom` carry PostGIS `GIST` spatial indexes for map bounding-box queries (`ST_MakeEnvelope` / `ST_DWithin`).
