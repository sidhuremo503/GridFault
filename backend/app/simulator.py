from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone
from typing import Optional

from .graph_engine import GridGraphEngine
from .grid_generator import SmartMeter
from .schemas import Phase, SimulationScenarioIn, TelemetryEventIn


def _now_iso() -> datetime:
    return datetime.now(timezone.utc)


def generate_scenario_events(
    graph: GridGraphEngine,
    meters: list[SmartMeter],
    req: SimulationScenarioIn,
) -> tuple[list[TelemetryEventIn], list[str], str]:
    """
    Generate realistic AMI/SCADA-like telemetry events for a chosen outage scenario.
    Returns: (events, ground_truth_edge_ids, description_note).
    """
    rng = random.Random(req.seed if req.seed is not None else random.randint(1, 1_000_000))
    now = _now_iso()
    run_tag = uuid.uuid4().hex[:8]
    events: list[TelemetryEventIn] = []
    ground_truth: list[str] = []

    meters_by_node: dict[str, list[SmartMeter]] = {}
    for m in meters:
        meters_by_node.setdefault(m.network_node_id, []).append(m)

    active_edges = [
        e for e in graph.edges.values() if e.id in graph.active_tree_edges and (not req.feeder_id or e.feeder_id == req.feeder_id)
    ]
    lt_edges = [e for e in active_edges if e.edge_type == "LT_SECTION"]
    dtr_edges = [e for e in active_edges if e.edge_type == "TRANSFORMER"]
    brk_edges = [e for e in active_edges if e.edge_type == "BREAKER"]

    def pick_edge(pool: list) -> str:
        if req.target_edge_id and req.target_edge_id in graph.active_tree_edges:
            return req.target_edge_id
        return rng.choice(pool).id

    def meters_under(edge_id: str) -> list[SmartMeter]:
        out: list[SmartMeter] = []
        for nid in graph.downstream_nodes(edge_id):
            out.extend(meters_by_node.get(nid, []))
        return out

    def emit_fault_on_edge(
        edge_id: str,
        *,
        emit_relay: bool,
        phase_filter: Optional[Phase],
        comm_loss_rate: float,
        emit_sag: bool = True,
    ) -> None:
        affected = meters_under(edge_id)
        if phase_filter and phase_filter in {"R", "Y", "B"}:
            affected = [m for m in affected if m.phase == phase_filter]
        if emit_relay:
            events.append(
                TelemetryEventIn(
                    event_id=f"SIM-{run_tag}-RLY-{edge_id}",
                    event_type="PROTECTION_TRIP",
                    edge_id=edge_id,
                    source="PROTECTION_RELAY",
                    timestamp=now,
                )
            )
        if emit_sag:
            ch = graph.edge_child_node(edge_id)
            if ch:
                events.append(
                    TelemetryEventIn(
                        event_id=f"SIM-{run_tag}-SAG-{ch}",
                        event_type="VOLTAGE_SAG",
                        node_id=ch,
                        voltage_v=142.0,
                        source="PROTECTION_RELAY",
                        timestamp=now,
                    )
                )
        for m in affected:
            if rng.random() < comm_loss_rate:
                ev_type = "COMM_LOSS"
                volt = None
            else:
                ev_type = "LAST_GASP"
                volt = 0.0
            events.append(
                TelemetryEventIn(
                    event_id=f"SIM-{run_tag}-{m.id}",
                    event_type=ev_type,
                    meter_id=m.id,
                    node_id=m.network_node_id,
                    phase=m.phase,
                    voltage_v=volt,
                    source="SMART_METER",
                    timestamp=now,
                )
            )
        # Add realistic customer complaints on ~10% of out meters
        for m in rng.sample(affected, k=min(len(affected), max(1, len(affected) // 12))):
            events.append(
                TelemetryEventIn(
                    event_id=f"SIM-{run_tag}-CUST-{m.id}",
                    event_type="CUSTOMER_REPORT",
                    meter_id=m.id,
                    node_id=m.network_node_id,
                    phase=m.phase,
                    source="CUSTOMER_APP",
                    timestamp=now,
                )
            )

    def inject_background_false_alarms(excluded_ids: set[str], rate: float) -> None:
        if rate <= 0:
            return
        pool = [m for m in meters if m.id not in excluded_ids]
        # Keep false alarms sparse across the grid to mimic noisy meter telemetry
        count = max(1, min(25, int(len(pool) * rate * 0.15)))
        for m in rng.sample(pool, k=min(count, len(pool))):
            events.append(
                TelemetryEventIn(
                    event_id=f"SIM-{run_tag}-NOISE-{m.id}",
                    event_type="POWER_OUT",
                    meter_id=m.id,
                    node_id=m.network_node_id,
                    phase=m.phase,
                    voltage_v=0.0,
                    source="SMART_METER",
                    timestamp=now,
                )
            )

    note = ""
    if req.scenario == "SECTION_FAULT":
        eid = pick_edge(lt_edges)
        ground_truth = [eid]
        emit_fault_on_edge(eid, emit_relay=False, phase_filter=None, comm_loss_rate=req.comm_loss_rate)
        note = f"Injected LT distribution section fault on {eid} ({int(req.comm_loss_rate * 100)}% silent meters)."
    elif req.scenario == "NOISY_SECTION_FAULT":
        eid = pick_edge(lt_edges)
        ground_truth = [eid]
        cl = max(0.25, req.comm_loss_rate)
        emit_fault_on_edge(eid, emit_relay=False, phase_filter=None, comm_loss_rate=cl, emit_sag=False)
        affected_ids = {m.id for m in meters_under(eid)}
        inject_background_false_alarms(affected_ids, max(0.05, req.false_alarm_rate))
        note = f"Injected noisy LT fault on {eid} ({int(cl * 100)}% COMM_LOSS + stray false alarms)."
    elif req.scenario == "TRANSFORMER_FAULT":
        eid = pick_edge(dtr_edges)
        ground_truth = [eid]
        emit_fault_on_edge(eid, emit_relay=True, phase_filter=None, comm_loss_rate=req.comm_loss_rate)
        note = f"Injected 11/0.415kV transformer outage with protection trip on {eid}."
    elif req.scenario == "FEEDER_TRIP":
        eid = pick_edge(brk_edges)
        ground_truth = [eid]
        emit_fault_on_edge(eid, emit_relay=True, phase_filter=None, comm_loss_rate=req.comm_loss_rate)
        note = f"Injected 11kV feeder breaker trip on {eid}."
    elif req.scenario == "SINGLE_PHASE_FAULT":
        eid = pick_edge(lt_edges)
        phase: Phase = req.target_phase if req.target_phase in {"R", "Y", "B"} else "R"
        ground_truth = [eid]
        emit_fault_on_edge(eid, emit_relay=False, phase_filter=phase, comm_loss_rate=req.comm_loss_rate)
        note = f"Injected single-phase ({phase}-phase) fault on {eid}; other phases remain healthy."
    elif req.scenario == "COMMS_LOSS_STORM":
        target_pool = rng.sample(meters, k=min(120, len(meters)))
        for m in target_pool:
            events.append(
                TelemetryEventIn(
                    event_id=f"SIM-{run_tag}-CL-{m.id}",
                    event_type="COMM_LOSS",
                    meter_id=m.id,
                    node_id=m.network_node_id,
                    phase=m.phase,
                    source="SMART_METER",
                    timestamp=now,
                )
            )
        note = f"Simulated cellular/RF mesh drop on {len(target_pool)} meters — expected 0 outage incidents."
    elif req.scenario == "CONCURRENT_FAULTS":
        # Pick 2 LT sections from different DTRs (often different feeders) to prove multi-incident separation
        e1 = pick_edge(lt_edges)
        e1_parent = graph.edges[e1].source_node
        other_pool = [e for e in lt_edges if e.id != e1 and e.source_node != e1_parent]
        e2 = rng.choice(other_pool).id if other_pool else e1
        ground_truth = [e1, e2]
        emit_fault_on_edge(e1, emit_relay=False, phase_filter=None, comm_loss_rate=req.comm_loss_rate)
        emit_fault_on_edge(e2, emit_relay=False, phase_filter=None, comm_loss_rate=req.comm_loss_rate)
        note = f"Injected 2 simultaneous faults on {e1} and {e2} to test multi-cluster correlation."

    if req.scenario in {"SECTION_FAULT", "TRANSFORMER_FAULT", "FEEDER_TRIP", "SINGLE_PHASE_FAULT"} and req.false_alarm_rate > 0:
        excluded = {m.id for eid in ground_truth for m in meters_under(eid)}
        inject_background_false_alarms(excluded, req.false_alarm_rate)

    return events, ground_truth, note
