from app.graph_engine import GridGraphEngine
from app.grid_generator import generate_bengaluru_grid
from app.localisation import localize_outages
from app.schemas import SimulationScenarioIn
from app.simulator import generate_scenario_events


def _build():
    grid = generate_bengaluru_grid(seed=42, meters_per_section=40)
    graph = GridGraphEngine(
        nodes=grid.nodes,
        edges=grid.edges,
        road_nodes=grid.road_nodes,
        road_edges=grid.road_edges,
        grid_node_to_road_node=grid.grid_node_to_road_node,
    )
    return grid, graph


def _apply_events(meters, events):
    ms = {m.id: "HEALTHY" for m in meters}
    alarms = set()
    sags = set()
    for ev in events:
        if ev.event_type in {"LAST_GASP", "POWER_OUT"} and ev.meter_id:
            ms[ev.meter_id] = "POWER_OUT"
        elif ev.event_type == "COMM_LOSS" and ev.meter_id:
            ms[ev.meter_id] = "COMM_LOSS"
        elif ev.event_type in {"PROTECTION_TRIP", "BREAKER_OPEN"} and ev.edge_id:
            alarms.add(ev.edge_id)
        elif ev.event_type == "VOLTAGE_SAG" and ev.node_id:
            sags.add(ev.node_id)
    return ms, alarms, sags


def test_healthy_penalty_ranks_lt_section_above_parent_dtr() -> None:
    grid, graph = _build()
    events, gt, _ = generate_scenario_events(
        graph,
        grid.meters,
        SimulationScenarioIn(
            scenario="SECTION_FAULT",
            target_edge_id="E-SEC-DTR-IND-1A-B",
            comm_loss_rate=0.0,
            false_alarm_rate=0.0,
            seed=7,
        ),
    )
    ms, alarms, sags = _apply_events(grid.meters, events)
    clusters = localize_outages(graph, grid.meters, ms, alarms, sags)
    assert len(clusters) == 1
    top = clusters[0].candidates[0]
    assert top.edge_id == gt[0]
    assert top.breakdown.healthy_downstream == 0
    assert top.breakdown.precision == 1.0


def test_comms_loss_storm_creates_zero_false_incidents() -> None:
    grid, graph = _build()
    events, _, _ = generate_scenario_events(
        graph,
        grid.meters,
        SimulationScenarioIn(scenario="COMMS_LOSS_STORM", seed=11),
    )
    ms, alarms, sags = _apply_events(grid.meters, events)
    assert localize_outages(graph, grid.meters, ms, alarms, sags) == []


def test_single_phase_fault_localized_with_high_purity() -> None:
    grid, graph = _build()
    events, gt, _ = generate_scenario_events(
        graph,
        grid.meters,
        SimulationScenarioIn(
            scenario="SINGLE_PHASE_FAULT",
            target_edge_id="E-SEC-DTR-KRM-1A-A",
            target_phase="Y",
            comm_loss_rate=0.05,
            false_alarm_rate=0.0,
            seed=19,
        ),
    )
    ms, alarms, sags = _apply_events(grid.meters, events)
    clusters = localize_outages(graph, grid.meters, ms, alarms, sags)
    assert len(clusters) == 1
    assert clusters[0].fault_scope == "SINGLE_PHASE"
    assert clusters[0].dominant_phase == "Y"
    assert clusters[0].candidates[0].edge_id == gt[0]


def test_concurrent_faults_produce_separate_incidents() -> None:
    grid, graph = _build()
    events, gt, _ = generate_scenario_events(
        graph,
        grid.meters,
        SimulationScenarioIn(scenario="CONCURRENT_FAULTS", comm_loss_rate=0.05, false_alarm_rate=0.0, seed=29),
    )
    ms, alarms, sags = _apply_events(grid.meters, events)
    clusters = localize_outages(graph, grid.meters, ms, alarms, sags)
    assert len(clusters) == 2
    top_edges = {c.candidates[0].edge_id for c in clusters}
    assert top_edges == set(gt)


def test_high_comm_loss_reduces_confidence_and_adds_note() -> None:
    grid, graph = _build()
    clean_ev, _, _ = generate_scenario_events(
        graph,
        grid.meters,
        SimulationScenarioIn(
            scenario="SECTION_FAULT",
            target_edge_id="E-SEC-DTR-IND-2C-A",
            comm_loss_rate=0.0,
            false_alarm_rate=0.0,
            seed=3,
        ),
    )
    noisy_ev, _, _ = generate_scenario_events(
        graph,
        grid.meters,
        SimulationScenarioIn(
            scenario="SECTION_FAULT",
            target_edge_id="E-SEC-DTR-IND-2C-A",
            comm_loss_rate=0.40,
            false_alarm_rate=0.0,
            seed=3,
        ),
    )
    c_clean = localize_outages(graph, grid.meters, *_apply_events(grid.meters, clean_ev))[0]
    c_noisy = localize_outages(graph, grid.meters, *_apply_events(grid.meters, noisy_ev))[0]
    assert c_noisy.top_confidence < c_clean.top_confidence
    assert c_noisy.uncertainty_note is not None
