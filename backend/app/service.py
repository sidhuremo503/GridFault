from __future__ import annotations

import asyncio
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Any, Optional

from .config import settings
from .cpp_bridge import active_engine_name
from .db import GridFaultDB
from .evaluator import run_evaluation_suite
from .event_bus import EventBus, InMemoryEventBus
from .graph_engine import GridGraphEngine
from .grid_generator import SyntheticGrid, generate_bengaluru_grid
from .localisation import LocalisationWeights, OutageClusterResult, localize_outages
from .schemas import (
    CrewDepotOut,
    EvalReportOut,
    EvalRunIn,
    FeederOut,
    IncidentOut,
    IncidentPriority,
    IncidentTimelineEntry,
    IngestResultOut,
    MeterStatusSummaryOut,
    NetworkEdgeOut,
    NetworkNodeOut,
    RouteOptionOut,
    SimulationResultOut,
    SimulationScenarioIn,
    SubstationOut,
    TelemetryEventIn,
    TopologySummaryOut,
    TransformerOut,
)
from .simulator import generate_scenario_events


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class GridFaultService:
    """Orchestrates topology snapshots, event ingestion, localisation, incidents, and crew dispatch."""

    def __init__(self, db_path: Optional[str] = None, event_bus: Optional[EventBus] = None) -> None:
        self.grid: SyntheticGrid = generate_bengaluru_grid(
            seed=settings.grid_seed,
            meters_per_section=settings.meters_per_section,
        )
        self.db = GridFaultDB(db_path or settings.sqlite_path)
        self.db.seed_grid(self.grid, version_id=1)

        self.topology_version_id: int = self.db.latest_topology_version()
        self.switch_states: dict[str, str] = self.db.load_switch_states()
        self.graph: GridGraphEngine = self._build_graph()

        self.meters_by_id = {m.id: m for m in self.grid.meters}
        self.feeders_by_id = {f.id: f for f in self.grid.feeders}
        self.teams_by_id = {t.id: t for t in self.grid.teams}

        # Fast operational caches backed by SQLite
        self.meter_status: dict[str, str] = self.db.load_meter_statuses()
        self.protection_alarms: set[str] = set()
        self.voltage_sag_nodes: set[str] = set()

        persisted_incidents = self.db.load_incidents()
        self.incidents_by_id: dict[str, IncidentOut] = {i.id: i for i in persisted_incidents}
        self.incidents_by_dedup: dict[str, IncidentOut] = {i.dedup_key: i for i in persisted_incidents}

        team_states = self.db.load_team_states()
        self.team_availability: dict[str, str] = {
            t.id: team_states.get(t.id, ("AVAILABLE", None))[0] for t in self.grid.teams
        }
        self.team_incident: dict[str, Optional[str]] = {
            t.id: team_states.get(t.id, ("AVAILABLE", None))[1] for t in self.grid.teams
        }

        self.weights = LocalisationWeights(
            w_topology=settings.default_w_topology,
            w_telemetry=settings.default_w_telemetry,
            w_protection=settings.default_w_protection,
        )
        self.event_bus: EventBus = event_bus or InMemoryEventBus()
        self._event_timestamps: deque[float] = deque(maxlen=10_000)
        self._ws_clients: set[asyncio.Queue[str]] = set()

    def _build_graph(self) -> GridGraphEngine:
        return GridGraphEngine(
            nodes=self.grid.nodes,
            edges=self.grid.edges,
            switch_states=self.switch_states,
            road_nodes=self.grid.road_nodes,
            road_edges=self.grid.road_edges,
            grid_node_to_road_node=self.grid.grid_node_to_road_node,
        )

    def register_ws(self) -> asyncio.Queue[str]:
        q: asyncio.Queue[str] = asyncio.Queue(maxsize=64)
        self._ws_clients.add(q)
        return q

    def unregister_ws(self, q: asyncio.Queue[str]) -> None:
        self._ws_clients.discard(q)

    def _broadcast(self, event_name: str, payload: dict[str, Any]) -> None:
        import json

        msg = json.dumps({"type": event_name, "data": payload})
        for q in list(self._ws_clients):
            try:
                if q.full():
                    q.get_nowait()
                q.put_nowait(msg)
            except asyncio.QueueEmpty:
                pass
            except asyncio.QueueFull:
                pass

    def _compute_priority(self, critical_count: int, affected_count: int, fault_scope: str) -> IncidentPriority:
        if critical_count > 0 or affected_count >= 160:
            return "CRITICAL"
        if affected_count >= 60 or fault_scope == "THREE_PHASE":
            return "HIGH"
        if affected_count >= 20:
            return "MEDIUM"
        return "LOW"

    def _compute_routes_for_node(self, target_node_id: str) -> list[RouteOptionOut]:
        options: list[RouteOptionOut] = []
        for team in self.grid.teams:
            route = self.graph.shortest_route(team.road_node_id, target_node_id)
            if route is None:
                continue
            options.append(
                RouteOptionOut(
                    team_id=team.id,
                    team_name=team.team_name,
                    availability=self.team_availability.get(team.id, "AVAILABLE"),
                    distance_km=route.distance_km,
                    eta_minutes=route.eta_minutes,
                    route_coords=route.coords,
                )
            )
        # Prefer available teams first, then shortest ETA via Dijkstra
        options.sort(key=lambda r: (0 if r.availability == "AVAILABLE" else 1, r.eta_minutes))
        return options

    def get_topology(self) -> TopologySummaryOut:
        node_stats: dict[str, dict[str, int]] = {
            n.id: {"total": 0, "out": 0, "ok": 0, "cl": 0, "crit": 0} for n in self.grid.nodes
        }
        for m in self.grid.meters:
            st = self.meter_status.get(m.id, "HEALTHY")
            bucket = node_stats[m.network_node_id]
            bucket["total"] += 1
            if st == "POWER_OUT":
                bucket["out"] += 1
                if m.priority_tier in {"HOSPITAL", "WATER_PUMP"}:
                    bucket["crit"] += 1
            elif st == "HEALTHY":
                bucket["ok"] += 1
            elif st in {"COMM_LOSS", "PREPAID_DISCONNECT"}:
                bucket["cl"] += 1

        nodes_out = [
            NetworkNodeOut(
                id=n.id,
                label=n.label,
                node_type=n.node_type,
                feeder_id=self.graph.effective_feeder.get(n.id) or n.feeder_id,
                area_name=n.area_name,
                lat=n.lat,
                lng=n.lng,
                meter_count=node_stats[n.id]["total"],
                out_count=node_stats[n.id]["out"],
                healthy_count=node_stats[n.id]["ok"],
                comm_loss_count=node_stats[n.id]["cl"],
                critical_loads=node_stats[n.id]["crit"],
            )
            for n in self.grid.nodes
        ]
        edges_out = [
            NetworkEdgeOut(
                id=e.id,
                label=e.label,
                source_node=e.source_node,
                target_node=e.target_node,
                feeder_id=e.feeder_id,
                edge_type=e.edge_type,
                switch_state=self.switch_states.get(e.id, e.switch_state),  # type: ignore[arg-type]
                length_m=e.length_m,
                protection_alarm=e.id in self.protection_alarms,
                is_active_tree_edge=e.id in self.graph.active_tree_edges,
            )
            for e in self.grid.edges
        ]
        return TopologySummaryOut(
            topology_version_id=self.topology_version_id,
            city_label=self.grid.city_label,
            data_notice="Read-only decision support platform using 100% synthetic Bengaluru-style distribution telemetry.",
            substations=[
                SubstationOut(id=s.id, name=s.name, code=s.code, voltage_kv=s.voltage_kv, lat=s.lat, lng=s.lng)
                for s in self.grid.substations
            ],
            feeders=[
                FeederOut(id=f.id, substation_id=f.substation_id, name=f.name, color=f.color)
                for f in self.grid.feeders
            ],
            transformers=[
                TransformerOut(
                    id=t.id,
                    feeder_id=t.feeder_id,
                    node_id=t.node_id,
                    name=t.name,
                    capacity_kva=t.capacity_kva,
                    lat=t.lat,
                    lng=t.lng,
                )
                for t in self.grid.transformers
            ],
            nodes=nodes_out,
            edges=edges_out,
            teams=self.get_teams(),
            total_meters=len(self.grid.meters),
            engine_backend=active_engine_name(),
        )

    def get_summary(self) -> MeterStatusSummaryOut:
        healthy = power_out = comm_loss = prepaid = critical_out = 0
        for m in self.grid.meters:
            st = self.meter_status.get(m.id, "HEALTHY")
            if st == "HEALTHY":
                healthy += 1
            elif st == "POWER_OUT":
                power_out += 1
                if m.priority_tier in {"HOSPITAL", "WATER_PUMP"}:
                    critical_out += 1
            elif st == "COMM_LOSS":
                comm_loss += 1
            elif st == "PREPAID_DISCONNECT":
                prepaid += 1

        now_m = time.monotonic()
        recent_count = sum(1 for ts in self._event_timestamps if now_m - ts <= 60.0)
        active_inc = sum(1 for i in self.incidents_by_id.values() if i.status != "RESOLVED")
        return MeterStatusSummaryOut(
            total_meters=len(self.grid.meters),
            healthy=healthy,
            power_out=power_out,
            comm_loss=comm_loss,
            prepaid_disconnect=prepaid,
            critical_out=critical_out,
            active_incidents=active_inc,
            topology_version_id=self.topology_version_id,
            engine_backend=active_engine_name(),
            recent_events_per_min=float(recent_count),
        )

    def get_teams(self) -> list[CrewDepotOut]:
        return [
            CrewDepotOut(
                id=t.id,
                team_name=t.team_name,
                zone=t.zone,
                lat=t.lat,
                lng=t.lng,
                road_node_id=t.road_node_id,
                availability=self.team_availability.get(t.id, "AVAILABLE"),  # type: ignore[arg-type]
                current_incident_id=self.team_incident.get(t.id),
            )
            for t in self.grid.teams
        ]

    def get_incidents(self, status: Optional[str] = None) -> list[IncidentOut]:
        items = list(self.incidents_by_id.values())
        if status and status.upper() != "ALL":
            if status.upper() == "ACTIVE":
                items = [i for i in items if i.status != "RESOLVED"]
            else:
                items = [i for i in items if i.status == status.upper()]
        priority_rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        items.sort(
            key=lambda i: (
                1 if i.status == "RESOLVED" else 0,
                priority_rank.get(i.priority, 4),
                -i.affected_meter_count,
                i.updated_at,
            )
        )
        return items

    def get_incident(self, incident_id: str) -> Optional[IncidentOut]:
        return self.incidents_by_id.get(incident_id)

    def _sync_incidents_from_clusters(self, clusters: list[OutageClusterResult]) -> None:
        now = _utc_now()
        active_keys: set[str] = set()
        cluster_by_key: dict[str, str] = {}

        for cl in clusters:
            active_keys.add(cl.cluster_key)
            feeder_name = self.feeders_by_id[cl.feeder_id].name if cl.feeder_id in self.feeders_by_id else cl.feeder_id
            top_target = cl.candidates[0].target_node if cl.candidates else cl.lca_node_id
            routes = self._compute_routes_for_node(top_target)
            priority = self._compute_priority(cl.affected_critical_count, len(cl.affected_meter_ids), cl.fault_scope)

            existing = self.incidents_by_dedup.get(cl.cluster_key)
            if existing and existing.status != "RESOLVED":
                existing.topology_version_id = self.topology_version_id
                existing.priority = priority
                existing.fault_scope = cl.fault_scope
                existing.dominant_phase = cl.dominant_phase
                existing.affected_meter_count = len(cl.affected_meter_ids)
                existing.affected_critical_count = cl.affected_critical_count
                existing.affected_areas = cl.affected_areas
                existing.lca_node_id = cl.lca_node_id
                existing.lca_node_label = cl.lca_node_label
                existing.confidence_label = cl.confidence_label
                existing.top_confidence = cl.top_confidence
                existing.uncertainty_note = cl.uncertainty_note
                existing.candidates = cl.candidates
                existing.recommended_routes = routes
                existing.updated_at = now
                self.db.upsert_incident(existing)
                cluster_by_key[cl.cluster_key] = existing.id
            else:
                inc_id = f"INC-{uuid.uuid4().hex[:6].upper()}"
                dedup_key = cl.cluster_key if existing is None else f"{cl.cluster_key}:{uuid.uuid4().hex[:4]}"
                top_cand = cl.candidates[0]
                inc = IncidentOut(
                    id=inc_id,
                    dedup_key=dedup_key,
                    topology_version_id=self.topology_version_id,
                    feeder_id=cl.feeder_id,
                    feeder_name=feeder_name,
                    status="OPEN",
                    priority=priority,
                    fault_scope=cl.fault_scope,
                    dominant_phase=cl.dominant_phase,
                    affected_meter_count=len(cl.affected_meter_ids),
                    affected_critical_count=cl.affected_critical_count,
                    affected_areas=cl.affected_areas,
                    lca_node_id=cl.lca_node_id,
                    lca_node_label=cl.lca_node_label,
                    confidence_label=cl.confidence_label,
                    top_confidence=cl.top_confidence,
                    uncertainty_note=cl.uncertainty_note,
                    candidates=cl.candidates,
                    recommended_routes=routes,
                    opened_at=now,
                    updated_at=now,
                    timeline=[
                        IncidentTimelineEntry(
                            timestamp=now,
                            action="DETECTED",
                            detail=(
                                f"Correlated {len(cl.affected_meter_ids)} outage meter(s) under {cl.lca_node_label}. "
                                f"Top candidate: {top_cand.edge_label} ({top_cand.confidence_score * 100:.0f}% confidence)."
                            ),
                            actor="GridFault Engine",
                        )
                    ],
                )
                self.incidents_by_id[inc.id] = inc
                self.incidents_by_dedup[inc.dedup_key] = inc
                self.db.upsert_incident(inc)
                cluster_by_key[cl.cluster_key] = inc.id

        # Supersede stale active incidents whose cluster merged into a broader fault or cleared
        current_ids = set(cluster_by_key.values())
        for inc in list(self.incidents_by_id.values()):
            if inc.status == "RESOLVED" or inc.id in current_ids:
                continue
            if inc.dedup_key in active_keys:
                continue
            # Check whether a new active cluster subsumes this incident's areas on the same feeder
            superseded_by = next(
                (
                    cl
                    for cl in clusters
                    if cl.feeder_id == inc.feeder_id
                    and (set(inc.affected_areas) & set(cl.affected_areas))
                ),
                None,
            )
            if superseded_by is None:
                continue
            target_id = cluster_by_key.get(superseded_by.cluster_key)
            inc.status = "RESOLVED"
            inc.resolved_at = now
            inc.updated_at = now
            if inc.assigned_team_id:
                self.team_availability[inc.assigned_team_id] = "AVAILABLE"
                self.team_incident[inc.assigned_team_id] = None
                self.db.set_team_available(inc.assigned_team_id)
            inc.timeline.append(
                IncidentTimelineEntry(
                    timestamp=now,
                    action="SUPERSEDED",
                    detail=f"Merged into broader correlated outage cluster {target_id or ''} on {inc.feeder_name}.",
                    actor="GridFault Engine",
                )
            )
            self.db.upsert_incident(inc)

    async def ingest_events(self, events: list[TelemetryEventIn]) -> IngestResultOut:
        t0 = time.perf_counter()
        # 1. Publish into EventBus (Redis Streams when configured, asyncio queue otherwise)
        await self.event_bus.publish_batch(events)
        queued = await self.event_bus.drain(max_items=max(5000, len(events)))

        # 2. Deduplicate durably via event_id primary key
        accepted, duplicates = self.db.record_events(queued)
        rejected = 0
        now_iso = _utc_now()
        now_mono = time.monotonic()
        meter_updates: list[tuple[str, str, str]] = []

        for ev in accepted:
            self._event_timestamps.append(now_mono)
            ts_str = ev.timestamp.isoformat() if ev.timestamp else now_iso

            if ev.event_type in {"LAST_GASP", "POWER_OUT", "CUSTOMER_REPORT"}:
                if not ev.meter_id or ev.meter_id not in self.meters_by_id:
                    rejected += 1
                    continue
                self.meter_status[ev.meter_id] = "POWER_OUT"
                meter_updates.append(("POWER_OUT", ts_str, ev.meter_id))
            elif ev.event_type in {"VOLTAGE_OK", "RESTORED"}:
                if ev.meter_id and ev.meter_id in self.meters_by_id:
                    self.meter_status[ev.meter_id] = "HEALTHY"
                    meter_updates.append(("HEALTHY", ts_str, ev.meter_id))
                elif ev.edge_id:
                    self.protection_alarms.discard(ev.edge_id)
            elif ev.event_type == "COMM_LOSS":
                if not ev.meter_id or ev.meter_id not in self.meters_by_id:
                    rejected += 1
                    continue
                self.meter_status[ev.meter_id] = "COMM_LOSS"
                meter_updates.append(("COMM_LOSS", ts_str, ev.meter_id))
            elif ev.event_type == "PREPAID_DISCONNECT":
                if not ev.meter_id or ev.meter_id not in self.meters_by_id:
                    rejected += 1
                    continue
                self.meter_status[ev.meter_id] = "PREPAID_DISCONNECT"
                meter_updates.append(("PREPAID_DISCONNECT", ts_str, ev.meter_id))
            elif ev.event_type in {"PROTECTION_TRIP", "BREAKER_OPEN"}:
                if ev.edge_id and ev.edge_id in self.graph.edges:
                    self.protection_alarms.add(ev.edge_id)
                else:
                    rejected += 1
            elif ev.event_type == "BREAKER_CLOSED":
                if ev.edge_id:
                    self.protection_alarms.discard(ev.edge_id)
            elif ev.event_type == "VOLTAGE_SAG":
                if ev.node_id and ev.node_id in self.graph.nodes:
                    self.voltage_sag_nodes.add(ev.node_id)
                else:
                    rejected += 1

        if meter_updates:
            self.db.update_meter_statuses(meter_updates)

        # 3. Re-run fault localisation across the active topology snapshot
        if accepted:
            clusters = localize_outages(
                graph=self.graph,
                meters=self.grid.meters,
                meter_status=self.meter_status,
                protection_alarms=self.protection_alarms,
                voltage_sag_nodes=self.voltage_sag_nodes,
                weights=self.weights,
            )
            self._sync_incidents_from_clusters(clusters)

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        summary = self.get_summary()
        self._broadcast(
            "state_update",
            {
                "summary": summary.model_dump(),
                "incidents": [i.model_dump() for i in self.get_incidents()],
            },
        )
        return IngestResultOut(
            accepted=len(accepted),
            duplicates_ignored=duplicates,
            rejected=rejected,
            events_processed=len(accepted),
            active_incidents=summary.active_incidents,
            processing_ms=elapsed_ms,
            bus_backend=self.event_bus.backend_name,
        )

    def assign_team(self, incident_id: str, team_id: Optional[str] = None) -> IncidentOut:
        inc = self.incidents_by_id.get(incident_id)
        if not inc:
            raise KeyError(f"Incident {incident_id} not found")
        if inc.status == "RESOLVED":
            raise ValueError("Cannot assign crew to a resolved incident")

        target_node = inc.candidates[0].target_node if inc.candidates else inc.lca_node_id
        routes = self._compute_routes_for_node(target_node)
        if not routes:
            raise ValueError("No reachable crew route found on road network")

        if team_id:
            chosen = next((r for r in routes if r.team_id == team_id), None)
            if not chosen:
                raise KeyError(f"Team {team_id} not found")
        else:
            chosen = routes[0]

        # Release prior team if reassigned
        if inc.assigned_team_id and inc.assigned_team_id != chosen.team_id:
            self.team_availability[inc.assigned_team_id] = "AVAILABLE"
            self.team_incident[inc.assigned_team_id] = None
            self.db.set_team_available(inc.assigned_team_id)

        now = _utc_now()
        self.team_availability[chosen.team_id] = "DISPATCHED"
        self.team_incident[chosen.team_id] = inc.id
        self.db.record_assignment(inc.id, chosen.team_id, chosen.distance_km, chosen.eta_minutes)

        inc.assigned_team_id = chosen.team_id
        inc.assigned_team_name = chosen.team_name
        inc.dispatch_route = chosen
        inc.recommended_routes = routes
        inc.status = "ASSIGNED"
        inc.updated_at = now
        inc.timeline.append(
            IncidentTimelineEntry(
                timestamp=now,
                action="ASSIGNED",
                detail=(
                    f"Dispatched {chosen.team_name} via Dijkstra shortest route "
                    f"({chosen.distance_km} km, ETA {chosen.eta_minutes} min)."
                ),
                actor="Control Room Operator",
            )
        )
        self.db.upsert_incident(inc)
        self._broadcast("state_update", {"summary": self.get_summary().model_dump(), "incidents": [i.model_dump() for i in self.get_incidents()]})
        return inc

    def update_incident_status(self, incident_id: str, new_status: str, note: Optional[str] = None) -> IncidentOut:
        inc = self.incidents_by_id.get(incident_id)
        if not inc:
            raise KeyError(f"Incident {incident_id} not found")
        now = _utc_now()
        inc.status = new_status  # type: ignore[assignment]
        inc.updated_at = now
        if new_status == "ACKNOWLEDGED" and not inc.acknowledged_at:
            inc.acknowledged_at = now
        if new_status == "RESOLVED":
            inc.resolved_at = now
            if inc.assigned_team_id:
                self.team_availability[inc.assigned_team_id] = "AVAILABLE"
                self.team_incident[inc.assigned_team_id] = None
                self.db.set_team_available(inc.assigned_team_id)
            # Mark downstream meters of top candidate back to healthy & clear edge alarm for clean ops flow
            if inc.candidates:
                top_edge = inc.candidates[0].edge_id
                self.protection_alarms.discard(top_edge)
                updates: list[tuple[str, str, str]] = []
                ds_nodes = set(self.graph.downstream_nodes(top_edge))
                for m in self.grid.meters:
                    if m.network_node_id in ds_nodes and self.meter_status.get(m.id) == "POWER_OUT":
                        self.meter_status[m.id] = "HEALTHY"
                        updates.append(("HEALTHY", now, m.id))
                if updates:
                    self.db.update_meter_statuses(updates)

        inc.timeline.append(
            IncidentTimelineEntry(
                timestamp=now,
                action=new_status,
                detail=note or f"Incident status transitioned to {new_status}.",
                actor="Control Room Operator",
            )
        )
        self.db.upsert_incident(inc)
        self._broadcast("state_update", {"summary": self.get_summary().model_dump(), "incidents": [i.model_dump() for i in self.get_incidents()]})
        return inc

    def toggle_switch(self, edge_id: str, switch_state: str) -> TopologySummaryOut:
        if edge_id not in self.graph.edges:
            raise KeyError(f"Edge {edge_id} not found")
        self.switch_states[edge_id] = switch_state
        self.topology_version_id += 1
        desc = f"Switch {edge_id} toggled to {switch_state}"
        self.db.update_switch_state(edge_id, switch_state, self.topology_version_id, desc)
        self.graph = self._build_graph()
        topo = self.get_topology()
        self._broadcast("topology_update", topo.model_dump())
        return topo

    async def simulate(self, req: SimulationScenarioIn) -> SimulationResultOut:
        events, ground_truth, note = generate_scenario_events(self.graph, self.grid.meters, req)
        ingest = await self.ingest_events(events)
        active = self.get_incidents("ACTIVE")

        hit_top1: Optional[bool] = None
        hit_top3: Optional[bool] = None
        if ground_truth:
            top1_hits = 0
            top3_hits = 0
            for gt in ground_truth:
                best_rank = 999
                for inc in active:
                    for c in inc.candidates:
                        if c.edge_id == gt and c.rank < best_rank:
                            best_rank = c.rank
                if best_rank == 1:
                    top1_hits += 1
                if best_rank <= 3:
                    top3_hits += 1
            hit_top1 = top1_hits == len(ground_truth)
            hit_top3 = top3_hits == len(ground_truth)

        return SimulationResultOut(
            scenario=req.scenario,
            ground_truth_edges=ground_truth,
            injected_events=len(events),
            ingest_result=ingest,
            incidents=active,
            hit_top1=hit_top1,
            hit_top3=hit_top3,
            note=note,
        )

    def reset_grid(self) -> MeterStatusSummaryOut:
        self.db.reset_operational_state()
        for m in self.grid.meters:
            self.meter_status[m.id] = "HEALTHY"
        self.protection_alarms.clear()
        self.voltage_sag_nodes.clear()
        self.incidents_by_id.clear()
        self.incidents_by_dedup.clear()
        for t in self.grid.teams:
            self.team_availability[t.id] = "AVAILABLE"
            self.team_incident[t.id] = None
        self._event_timestamps.clear()
        summary = self.get_summary()
        self._broadcast("state_update", {"summary": summary.model_dump(), "incidents": []})
        return summary

    def evaluate(self, req: EvalRunIn) -> EvalReportOut:
        # Always evaluate against a clean copy of the active topology snapshot
        return run_evaluation_suite(self.graph, self.grid.meters, req)

    def get_recent_events(self, limit: int = 80) -> list[dict[str, Any]]:
        return self.db.recent_events(limit=limit)

    def get_sample_meters(self, node_id: Optional[str] = None, limit: int = 60) -> list[dict[str, Any]]:
        rows = [
            {
                "id": m.id,
                "meter_number": m.meter_number,
                "network_node_id": m.network_node_id,
                "customer_area": m.customer_area,
                "phase": m.phase,
                "priority_tier": m.priority_tier,
                "status": self.meter_status.get(m.id, "HEALTHY"),
            }
            for m in self.grid.meters
            if not node_id or m.network_node_id == node_id
        ]
        # Sort POWER_OUT & critical first so operator spots issues immediately
        order = {"POWER_OUT": 0, "COMM_LOSS": 1, "PREPAID_DISCONNECT": 2, "HEALTHY": 3}
        tier_order = {"HOSPITAL": 0, "WATER_PUMP": 1, "COMMERCIAL": 2, "RESIDENTIAL": 3}
        rows.sort(key=lambda r: (order.get(r["status"], 4), tier_order.get(r["priority_tier"], 4), r["id"]))
        return rows[:limit]
