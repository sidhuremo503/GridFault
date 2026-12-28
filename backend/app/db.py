from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Optional

from .grid_generator import SyntheticGrid
from .schemas import IncidentOut, TelemetryEventIn


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class GridFaultDB:
    """
    Transactional SQLite persistence layer mirroring `sql/schema_postgres.sql`.
    Provides durable storage for topology versions, smart meters, events (with
    idempotency unique keys), incidents, ranked fault candidates, crew assignments,
    and audit timelines without requiring an external DB process for local runs.
    """

    def __init__(self, path: str) -> None:
        self.path = path
        if path != ":memory:":
            parent = os.path.dirname(os.path.abspath(path))
            if parent:
                os.makedirs(parent, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA foreign_keys=ON;")
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS topology_versions (
                    version_id INTEGER PRIMARY KEY,
                    description TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS substations (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    code TEXT NOT NULL,
                    voltage_kv REAL NOT NULL,
                    lat REAL NOT NULL,
                    lng REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS feeders (
                    id TEXT PRIMARY KEY,
                    substation_id TEXT NOT NULL REFERENCES substations(id),
                    name TEXT NOT NULL,
                    color TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS network_nodes (
                    id TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    node_type TEXT NOT NULL,
                    feeder_id TEXT,
                    area_name TEXT NOT NULL,
                    lat REAL NOT NULL,
                    lng REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS transformers (
                    id TEXT PRIMARY KEY,
                    feeder_id TEXT NOT NULL REFERENCES feeders(id),
                    node_id TEXT NOT NULL REFERENCES network_nodes(id),
                    name TEXT NOT NULL,
                    capacity_kva INTEGER NOT NULL,
                    lat REAL NOT NULL,
                    lng REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS network_edges (
                    id TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    source_node TEXT NOT NULL REFERENCES network_nodes(id),
                    target_node TEXT NOT NULL REFERENCES network_nodes(id),
                    feeder_id TEXT NOT NULL,
                    edge_type TEXT NOT NULL,
                    switch_state TEXT NOT NULL,
                    length_m REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS smart_meters (
                    id TEXT PRIMARY KEY,
                    network_node_id TEXT NOT NULL REFERENCES network_nodes(id),
                    feeder_id TEXT NOT NULL,
                    customer_area TEXT NOT NULL,
                    phase TEXT NOT NULL,
                    priority_tier TEXT NOT NULL,
                    meter_number TEXT UNIQUE NOT NULL,
                    last_status TEXT NOT NULL DEFAULT 'HEALTHY',
                    last_seen_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS telemetry_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    meter_id TEXT,
                    edge_id TEXT,
                    node_id TEXT,
                    phase TEXT,
                    voltage_v REAL,
                    source TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS incidents (
                    id TEXT PRIMARY KEY,
                    dedup_key TEXT UNIQUE NOT NULL,
                    topology_version_id INTEGER NOT NULL,
                    feeder_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    fault_scope TEXT NOT NULL,
                    dominant_phase TEXT,
                    affected_meter_count INTEGER NOT NULL,
                    affected_critical_count INTEGER NOT NULL,
                    lca_node_id TEXT NOT NULL,
                    confidence_label TEXT NOT NULL,
                    top_confidence REAL NOT NULL,
                    uncertainty_note TEXT,
                    payload_json TEXT NOT NULL,
                    opened_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    acknowledged_at TEXT,
                    resolved_at TEXT
                );

                CREATE TABLE IF NOT EXISTS fault_candidates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
                    edge_id TEXT NOT NULL,
                    rank INTEGER NOT NULL,
                    confidence_score REAL NOT NULL,
                    raw_score REAL NOT NULL,
                    breakdown_json TEXT NOT NULL,
                    reasons_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS maintenance_teams (
                    id TEXT PRIMARY KEY,
                    team_name TEXT NOT NULL,
                    zone TEXT NOT NULL,
                    lat REAL NOT NULL,
                    lng REAL NOT NULL,
                    road_node_id TEXT NOT NULL,
                    availability TEXT NOT NULL DEFAULT 'AVAILABLE',
                    current_incident_id TEXT
                );

                CREATE TABLE IF NOT EXISTS assignments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
                    team_id TEXT NOT NULL REFERENCES maintenance_teams(id),
                    distance_km REAL NOT NULL,
                    eta_minutes REAL NOT NULL,
                    assigned_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_meters_node ON smart_meters(network_node_id);
                CREATE INDEX IF NOT EXISTS idx_meters_status ON smart_meters(last_status);
                CREATE INDEX IF NOT EXISTS idx_events_meter_ts ON telemetry_events(meter_id, timestamp DESC);
                CREATE INDEX IF NOT EXISTS idx_events_ts ON telemetry_events(timestamp DESC);
                CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents(status);
                CREATE INDEX IF NOT EXISTS idx_candidates_incident ON fault_candidates(incident_id, rank);
                """
            )
            self._conn.commit()

    def seed_grid(self, grid: SyntheticGrid, version_id: int = 1) -> None:
        now = _utc_now()
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("SELECT COUNT(*) FROM substations")
            if cur.fetchone()[0] > 0:
                return
            cur.execute(
                "INSERT INTO topology_versions(version_id, description, created_at) VALUES (?, ?, ?)",
                (version_id, f"Initial seed: {grid.city_label}", now),
            )
            cur.executemany(
                "INSERT INTO substations VALUES (?, ?, ?, ?, ?, ?)",
                [(s.id, s.name, s.code, s.voltage_kv, s.lat, s.lng) for s in grid.substations],
            )
            cur.executemany(
                "INSERT INTO feeders VALUES (?, ?, ?, ?)",
                [(f.id, f.substation_id, f.name, f.color) for f in grid.feeders],
            )
            cur.executemany(
                "INSERT INTO network_nodes VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(n.id, n.label, n.node_type, n.feeder_id, n.area_name, n.lat, n.lng) for n in grid.nodes],
            )
            cur.executemany(
                "INSERT INTO transformers VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(t.id, t.feeder_id, t.node_id, t.name, t.capacity_kva, t.lat, t.lng) for t in grid.transformers],
            )
            cur.executemany(
                "INSERT INTO network_edges VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (e.id, e.label, e.source_node, e.target_node, e.feeder_id, e.edge_type, e.switch_state, e.length_m)
                    for e in grid.edges
                ],
            )
            cur.executemany(
                """
                INSERT INTO smart_meters
                  (id, network_node_id, feeder_id, customer_area, phase, priority_tier, meter_number, last_status, last_seen_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'HEALTHY', ?)
                """,
                [
                    (m.id, m.network_node_id, m.feeder_id, m.customer_area, m.phase, m.priority_tier, m.meter_number, now)
                    for m in grid.meters
                ],
            )
            cur.executemany(
                "INSERT INTO maintenance_teams VALUES (?, ?, ?, ?, ?, ?, 'AVAILABLE', NULL)",
                [(t.id, t.team_name, t.zone, t.lat, t.lng, t.road_node_id) for t in grid.teams],
            )
            self._conn.commit()

    def load_switch_states(self) -> dict[str, str]:
        with self._lock:
            rows = self._conn.execute("SELECT id, switch_state FROM network_edges").fetchall()
            return {r["id"]: r["switch_state"] for r in rows}

    def latest_topology_version(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT MAX(version_id) AS v FROM topology_versions").fetchone()
            return int(row["v"]) if row and row["v"] is not None else 1

    def update_switch_state(self, edge_id: str, switch_state: str, new_version: int, description: str) -> None:
        now = _utc_now()
        with self._lock:
            self._conn.execute(
                "UPDATE network_edges SET switch_state = ? WHERE id = ?",
                (switch_state, edge_id),
            )
            self._conn.execute(
                "INSERT INTO topology_versions(version_id, description, created_at) VALUES (?, ?, ?)",
                (new_version, description, now),
            )
            self._conn.commit()

    def record_events(self, events: list[TelemetryEventIn]) -> tuple[list[TelemetryEventIn], int]:
        """Insert events idempotently via event_id PK; returns (new_events, duplicates_count)."""
        accepted: list[TelemetryEventIn] = []
        dups = 0
        now = _utc_now()
        with self._lock:
            cur = self._conn.cursor()
            for ev in events:
                ts = ev.timestamp.isoformat() if ev.timestamp else now
                cur.execute(
                    """
                    INSERT OR IGNORE INTO telemetry_events
                      (event_id, event_type, meter_id, edge_id, node_id, phase, voltage_v, source, timestamp)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ev.event_id,
                        ev.event_type,
                        ev.meter_id,
                        ev.edge_id,
                        ev.node_id,
                        ev.phase,
                        ev.voltage_v,
                        ev.source,
                        ts,
                    ),
                )
                if cur.rowcount == 1:
                    accepted.append(ev)
                else:
                    dups += 1
            self._conn.commit()
        return accepted, dups

    def update_meter_statuses(self, updates: list[tuple[str, str, str]]) -> None:
        if not updates:
            return
        with self._lock:
            self._conn.executemany(
                "UPDATE smart_meters SET last_status = ?, last_seen_at = ? WHERE id = ?",
                updates,
            )
            self._conn.commit()

    def load_meter_statuses(self) -> dict[str, str]:
        with self._lock:
            rows = self._conn.execute("SELECT id, last_status FROM smart_meters").fetchall()
            return {r["id"]: r["last_status"] for r in rows}

    def recent_events(self, limit: int = 80) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT event_id, event_type, meter_id, edge_id, node_id, phase, voltage_v, source, timestamp
                FROM telemetry_events ORDER BY rowid DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def upsert_incident(self, inc: IncidentOut) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute(
                """
                INSERT INTO incidents (
                    id, dedup_key, topology_version_id, feeder_id, status, priority,
                    fault_scope, dominant_phase, affected_meter_count, affected_critical_count,
                    lca_node_id, confidence_label, top_confidence, uncertainty_note,
                    payload_json, opened_at, updated_at, acknowledged_at, resolved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(dedup_key) DO UPDATE SET
                    topology_version_id = excluded.topology_version_id,
                    status = excluded.status,
                    priority = excluded.priority,
                    fault_scope = excluded.fault_scope,
                    dominant_phase = excluded.dominant_phase,
                    affected_meter_count = excluded.affected_meter_count,
                    affected_critical_count = excluded.affected_critical_count,
                    lca_node_id = excluded.lca_node_id,
                    confidence_label = excluded.confidence_label,
                    top_confidence = excluded.top_confidence,
                    uncertainty_note = excluded.uncertainty_note,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at,
                    acknowledged_at = excluded.acknowledged_at,
                    resolved_at = excluded.resolved_at
                """,
                (
                    inc.id,
                    inc.dedup_key,
                    inc.topology_version_id,
                    inc.feeder_id,
                    inc.status,
                    inc.priority,
                    inc.fault_scope,
                    inc.dominant_phase,
                    inc.affected_meter_count,
                    inc.affected_critical_count,
                    inc.lca_node_id,
                    inc.confidence_label,
                    inc.top_confidence,
                    inc.uncertainty_note,
                    inc.model_dump_json(),
                    inc.opened_at,
                    inc.updated_at,
                    inc.acknowledged_at,
                    inc.resolved_at,
                ),
            )
            cur.execute("DELETE FROM fault_candidates WHERE incident_id = ?", (inc.id,))
            cur.executemany(
                """
                INSERT INTO fault_candidates
                  (incident_id, edge_id, rank, confidence_score, raw_score, breakdown_json, reasons_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        inc.id,
                        c.edge_id,
                        c.rank,
                        c.confidence_score,
                        c.raw_score,
                        c.breakdown.model_dump_json(),
                        json.dumps(c.reasons),
                    )
                    for c in inc.candidates
                ],
            )
            self._conn.commit()

    def load_incidents(self) -> list[IncidentOut]:
        with self._lock:
            rows = self._conn.execute("SELECT payload_json FROM incidents ORDER BY updated_at DESC").fetchall()
            return [IncidentOut.model_validate_json(r["payload_json"]) for r in rows]

    def record_assignment(self, incident_id: str, team_id: str, distance_km: float, eta_minutes: float) -> None:
        now = _utc_now()
        with self._lock:
            self._conn.execute(
                "INSERT INTO assignments(incident_id, team_id, distance_km, eta_minutes, assigned_at) VALUES (?, ?, ?, ?, ?)",
                (incident_id, team_id, distance_km, eta_minutes, now),
            )
            self._conn.execute(
                "UPDATE maintenance_teams SET availability = 'DISPATCHED', current_incident_id = ? WHERE id = ?",
                (incident_id, team_id),
            )
            self._conn.commit()

    def set_team_available(self, team_id: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE maintenance_teams SET availability = 'AVAILABLE', current_incident_id = NULL WHERE id = ?",
                (team_id,),
            )
            self._conn.commit()

    def load_team_states(self) -> dict[str, tuple[str, Optional[str]]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, availability, current_incident_id FROM maintenance_teams"
            ).fetchall()
            return {r["id"]: (r["availability"], r["current_incident_id"]) for r in rows}

    def reset_operational_state(self) -> None:
        now = _utc_now()
        with self._lock:
            self._conn.execute("UPDATE smart_meters SET last_status = 'HEALTHY', last_seen_at = ?", (now,))
            self._conn.execute("UPDATE maintenance_teams SET availability = 'AVAILABLE', current_incident_id = NULL")
            self._conn.execute("DELETE FROM assignments")
            self._conn.execute("DELETE FROM fault_candidates")
            self._conn.execute("DELETE FROM incidents")
            self._conn.execute("DELETE FROM telemetry_events")
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()
