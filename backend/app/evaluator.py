from __future__ import annotations

import random
import statistics
import time
from collections import defaultdict

from .cpp_bridge import active_engine_name
from .graph_engine import GridGraphEngine
from .grid_generator import SmartMeter
from .localisation import LocalisationWeights, localize_outages
from .schemas import EvalNoiseBucketOut, EvalReportOut, EvalRunIn, SimulationScenarioIn, WeightConfigIn
from .simulator import generate_scenario_events

_FAULT_TYPES = [
    "SECTION_FAULT",
    "TRANSFORMER_FAULT",
    "FEEDER_TRIP",
    "SINGLE_PHASE_FAULT",
    "CONCURRENT_FAULTS",
]


def run_evaluation_suite(
    graph: GridGraphEngine,
    meters: list[SmartMeter],
    req: EvalRunIn,
) -> EvalReportOut:
    """
    Reproducible evaluation harness testing Top-1 / Top-3 / MRR localisation accuracy,
    confidence calibration, false-positive incidents under comms loss, and p95 latency.
    """
    t0 = time.perf_counter()
    wc = req.weights or WeightConfigIn()
    weights = LocalisationWeights(
        w_topology=wc.w_topology,
        w_telemetry=wc.w_telemetry,
        w_protection=wc.w_protection,
    )
    rng = random.Random(req.seed)

    buckets: list[EvalNoiseBucketOut] = []
    per_type_hits: dict[str, list[int]] = defaultdict(list)

    for noise in req.noise_levels:
        top1_hits = 0
        top3_hits = 0
        rr_sum = 0.0
        hit_confs: list[float] = []
        miss_confs: list[float] = []
        latencies_ms: list[float] = []
        fp_incidents = 0

        for i in range(req.scenarios_per_noise):
            stype = _FAULT_TYPES[i % len(_FAULT_TYPES)]
            sim_req = SimulationScenarioIn(
                scenario=stype,  # type: ignore[arg-type]
                comm_loss_rate=noise,
                false_alarm_rate=req.false_alarm_rate,
                target_phase=rng.choice(["R", "Y", "B"]),
                seed=rng.randint(1, 10_000_000),
            )
            events, ground_truth, _ = generate_scenario_events(graph, meters, sim_req)

            meter_status: dict[str, str] = {m.id: "HEALTHY" for m in meters}
            protection_alarms: set[str] = set()
            sag_nodes: set[str] = set()
            for ev in events:
                if ev.event_type in {"LAST_GASP", "POWER_OUT"} and ev.meter_id:
                    meter_status[ev.meter_id] = "POWER_OUT"
                elif ev.event_type == "COMM_LOSS" and ev.meter_id:
                    meter_status[ev.meter_id] = "COMM_LOSS"
                elif ev.event_type in {"PROTECTION_TRIP", "BREAKER_OPEN"} and ev.edge_id:
                    protection_alarms.add(ev.edge_id)
                elif ev.event_type == "VOLTAGE_SAG" and ev.node_id:
                    sag_nodes.add(ev.node_id)

            ts = time.perf_counter()
            clusters = localize_outages(
                graph=graph,
                meters=meters,
                meter_status=meter_status,
                protection_alarms=protection_alarms,
                voltage_sag_nodes=sag_nodes,
                weights=weights,
            )
            elapsed_ms = (time.perf_counter() - ts) * 1000.0
            latencies_ms.append(elapsed_ms)

            # Score each ground-truth edge against best matching cluster
            if stype == "CONCURRENT_FAULTS":
                matched_top1 = 0
                matched_top3 = 0
                rr_parts: list[float] = []
                for gt in ground_truth:
                    best_rank = 999
                    best_conf = 0.0
                    for cl in clusters:
                        for c in cl.candidates:
                            if c.edge_id == gt and c.rank < best_rank:
                                best_rank = c.rank
                                best_conf = c.confidence_score
                    if best_rank == 1:
                        matched_top1 += 1
                    if best_rank <= 3:
                        matched_top3 += 1
                    rr_parts.append(1.0 / best_rank if best_rank < 999 else 0.0)
                is_top1 = matched_top1 == len(ground_truth)
                is_top3 = matched_top3 == len(ground_truth)
                rr_sum += sum(rr_parts) / max(1, len(rr_parts))
                if clusters:
                    (hit_confs if is_top1 else miss_confs).append(clusters[0].top_confidence)
            else:
                gt = ground_truth[0]
                best_rank = 999
                best_conf = clusters[0].top_confidence if clusters else 0.0
                for cl in clusters:
                    for c in cl.candidates:
                        if c.edge_id == gt and c.rank < best_rank:
                            best_rank = c.rank
                            best_conf = cl.top_confidence
                is_top1 = best_rank == 1
                is_top3 = best_rank <= 3
                rr_sum += (1.0 / best_rank) if best_rank < 999 else 0.0
                (hit_confs if is_top1 else miss_confs).append(best_conf)

            if is_top1:
                top1_hits += 1
            if is_top3:
                top3_hits += 1
            per_type_hits[stype].append(1 if is_top1 else 0)

        # Verify zero false positives on comms-loss storms (5 trials per noise bucket)
        for _ in range(5):
            cl_events, _, _ = generate_scenario_events(
                graph,
                meters,
                SimulationScenarioIn(scenario="COMMS_LOSS_STORM", seed=rng.randint(1, 10_000_000)),
            )
            ms = {m.id: "HEALTHY" for m in meters}
            for ev in cl_events:
                if ev.event_type == "COMM_LOSS" and ev.meter_id:
                    ms[ev.meter_id] = "COMM_LOSS"
            res = localize_outages(graph, meters, ms, set(), set(), weights=weights)
            fp_incidents += len(res)

        sorted_lat = sorted(latencies_ms)
        p95_idx = min(len(sorted_lat) - 1, int(0.95 * len(sorted_lat)))
        n = max(1, req.scenarios_per_noise)
        buckets.append(
            EvalNoiseBucketOut(
                comm_loss_rate=round(noise, 2),
                total_scenarios=req.scenarios_per_noise,
                top1_accuracy=round(top1_hits / n, 4),
                top3_accuracy=round(top3_hits / n, 4),
                mrr=round(rr_sum / n, 4),
                avg_confidence_hit=round(statistics.mean(hit_confs), 3) if hit_confs else 0.0,
                avg_confidence_miss=round(statistics.mean(miss_confs), 3) if miss_confs else 0.0,
                false_positive_incidents=fp_incidents,
                avg_localize_ms=round(statistics.mean(latencies_ms), 2),
                p95_localize_ms=round(sorted_lat[p95_idx], 2),
            )
        )

    per_type_top1 = {
        k: round(sum(v) / max(1, len(v)), 4) for k, v in sorted(per_type_hits.items())
    }
    return EvalReportOut(
        engine_backend=active_engine_name(),
        grid_nodes=len(graph.nodes),
        grid_edges=len(graph.edges),
        total_meters=len(meters),
        weights=wc,
        buckets=buckets,
        per_type_top1=per_type_top1,
        total_runtime_ms=round((time.perf_counter() - t0) * 1000.0, 1),
    )
