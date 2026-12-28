-- GridFault production schema for PostgreSQL 16 + PostGIS 3.4
-- Features: spatial GIST indexes, declarative monthly partitioning on telemetry_events,
-- unique idempotency/dedup constraints, topology versioning, and transactional cascades.

CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS topology_versions (
    version_id      INTEGER PRIMARY KEY,
    description     TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS substations (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    code            TEXT NOT NULL UNIQUE,
    voltage_kv      DOUBLE PRECISION NOT NULL,
    location        GEOGRAPHY(POINT, 4326) NOT NULL
);

CREATE TABLE IF NOT EXISTS feeders (
    id              TEXT PRIMARY KEY,
    substation_id   TEXT NOT NULL REFERENCES substations(id),
    name            TEXT NOT NULL,
    color           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS network_nodes (
    id              TEXT PRIMARY KEY,
    label           TEXT NOT NULL,
    node_type       TEXT NOT NULL CHECK (node_type IN ('SUBSTATION','FEEDER_BREAKER','JUNCTION','TRANSFORMER','SECTION_LOAD')),
    feeder_id       TEXT REFERENCES feeders(id),
    area_name       TEXT NOT NULL,
    location        GEOGRAPHY(POINT, 4326) NOT NULL
);

CREATE TABLE IF NOT EXISTS transformers (
    id              TEXT PRIMARY KEY,
    feeder_id       TEXT NOT NULL REFERENCES feeders(id),
    node_id         TEXT NOT NULL REFERENCES network_nodes(id),
    name            TEXT NOT NULL,
    capacity_kva    INTEGER NOT NULL,
    location        GEOGRAPHY(POINT, 4326) NOT NULL
);

CREATE TABLE IF NOT EXISTS network_edges (
    id              TEXT PRIMARY KEY,
    label           TEXT NOT NULL,
    source_node     TEXT NOT NULL REFERENCES network_nodes(id),
    target_node     TEXT NOT NULL REFERENCES network_nodes(id),
    feeder_id       TEXT NOT NULL REFERENCES feeders(id),
    edge_type       TEXT NOT NULL CHECK (edge_type IN ('FEEDER_LINE','BREAKER','TRANSFORMER','LT_SECTION','TIE_SWITCH')),
    switch_state    TEXT NOT NULL CHECK (switch_state IN ('CLOSED','OPEN')),
    length_m        DOUBLE PRECISION NOT NULL,
    geom            GEOMETRY(LINESTRING, 4326)
);

CREATE TABLE IF NOT EXISTS smart_meters (
    id              TEXT PRIMARY KEY,
    network_node_id TEXT NOT NULL REFERENCES network_nodes(id),
    feeder_id       TEXT NOT NULL REFERENCES feeders(id),
    customer_area   TEXT NOT NULL,
    phase           TEXT NOT NULL CHECK (phase IN ('R','Y','B','3P')),
    priority_tier   TEXT NOT NULL CHECK (priority_tier IN ('HOSPITAL','WATER_PUMP','COMMERCIAL','RESIDENTIAL')),
    meter_number    TEXT NOT NULL UNIQUE,
    last_status     TEXT NOT NULL DEFAULT 'HEALTHY' CHECK (last_status IN ('HEALTHY','POWER_OUT','COMM_LOSS','PREPAID_DISCONNECT')),
    last_seen_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Partitioned high-volume smart-meter telemetry table
CREATE TABLE IF NOT EXISTS telemetry_events (
    event_id        TEXT NOT NULL,
    event_type      TEXT NOT NULL,
    meter_id        TEXT,
    edge_id         TEXT,
    node_id         TEXT,
    phase           TEXT,
    voltage_v       DOUBLE PRECISION,
    source          TEXT NOT NULL,
    event_ts        TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (event_id, event_ts)
) PARTITION BY RANGE (event_ts);

CREATE TABLE IF NOT EXISTS telemetry_events_2026_12 PARTITION OF telemetry_events
    FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');
CREATE TABLE IF NOT EXISTS telemetry_events_2027_01 PARTITION OF telemetry_events
    FOR VALUES FROM ('2027-01-01') TO ('2027-02-01');
CREATE TABLE IF NOT EXISTS telemetry_events_default PARTITION OF telemetry_events DEFAULT;

CREATE TABLE IF NOT EXISTS incidents (
    id                      TEXT PRIMARY KEY,
    dedup_key               TEXT NOT NULL UNIQUE,
    topology_version_id     INTEGER NOT NULL REFERENCES topology_versions(version_id),
    feeder_id               TEXT NOT NULL REFERENCES feeders(id),
    status                  TEXT NOT NULL CHECK (status IN ('OPEN','ACKNOWLEDGED','ASSIGNED','IN_PROGRESS','RESOLVED')),
    priority                TEXT NOT NULL CHECK (priority IN ('CRITICAL','HIGH','MEDIUM','LOW')),
    fault_scope             TEXT NOT NULL CHECK (fault_scope IN ('THREE_PHASE','SINGLE_PHASE','MIXED')),
    dominant_phase          TEXT,
    affected_meter_count    INTEGER NOT NULL,
    affected_critical_count INTEGER NOT NULL,
    lca_node_id             TEXT NOT NULL REFERENCES network_nodes(id),
    confidence_label        TEXT NOT NULL CHECK (confidence_label IN ('HIGH','MEDIUM','LOW')),
    top_confidence          DOUBLE PRECISION NOT NULL,
    uncertainty_note        TEXT,
    opened_at               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    acknowledged_at         TIMESTAMPTZ,
    resolved_at             TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS fault_candidates (
    id                  BIGSERIAL PRIMARY KEY,
    incident_id         TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    edge_id             TEXT NOT NULL REFERENCES network_edges(id),
    rank                INTEGER NOT NULL,
    confidence_score    DOUBLE PRECISION NOT NULL,
    raw_score           DOUBLE PRECISION NOT NULL,
    breakdown_json      JSONB NOT NULL,
    reasons_json        JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS maintenance_teams (
    id                  TEXT PRIMARY KEY,
    team_name           TEXT NOT NULL,
    zone                TEXT NOT NULL,
    location            GEOGRAPHY(POINT, 4326) NOT NULL,
    availability        TEXT NOT NULL DEFAULT 'AVAILABLE',
    current_incident_id TEXT REFERENCES incidents(id)
);

CREATE TABLE IF NOT EXISTS assignments (
    id              BIGSERIAL PRIMARY KEY,
    incident_id     TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    team_id         TEXT NOT NULL REFERENCES maintenance_teams(id),
    distance_km     DOUBLE PRECISION NOT NULL,
    eta_minutes     DOUBLE PRECISION NOT NULL,
    assigned_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes (B-Tree + PostGIS GIST)
CREATE INDEX IF NOT EXISTS idx_nodes_location ON network_nodes USING GIST (location);
CREATE INDEX IF NOT EXISTS idx_edges_geom ON network_edges USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_meters_node ON smart_meters (network_node_id);
CREATE INDEX IF NOT EXISTS idx_meters_status ON smart_meters (last_status);
CREATE INDEX IF NOT EXISTS idx_telemetry_meter_ts ON telemetry_events (meter_id, event_ts DESC);
CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents (status, priority);
CREATE INDEX IF NOT EXISTS idx_candidates_incident ON fault_candidates (incident_id, rank);
