from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Literal, Optional

from .cpp_bridge import get_cpp_module
from .graph_engine import GridGraphEngine
from .grid_generator import SmartMeter
from .schemas import FaultCandidateOut, Phase, ScoreBreakdownOut


@dataclass(frozen=True)
class LocalisationWeights:
    w_topology: float = 0.60
    w_telemetry: float = 0.20
    w_protection: float = 0.20

    def normalized(self) -> tuple[float, float, float]:
        s = self.w_topology + self.w_telemetry + self.w_protection
        if s <= 0:
            return (0.60, 0.20, 0.20)
        return (self.w_topology / s, self.w_telemetry / s, self.w_protection / s)


@dataclass
class OutageClusterResult:
    cluster_key: str
    feeder_id: str
    fault_scope: Literal["THREE_PHASE", "SINGLE_PHASE", "MIXED"]
    dominant_phase: Optional[Phase]
    affected_meter_ids: list[str]
    affected_critical_count: int
    affected_areas: list[str]
    lca_node_id: str
    lca_node_label: str
    candidates: list[FaultCandidateOut]
    confidence_label: Literal["HIGH", "MEDIUM", "LOW"]
    top_confidence: float
    uncertainty_note: Optional[str]


def _classify_fault_scope(out_meters: list[SmartMeter]) -> tuple[Literal["THREE_PHASE", "SINGLE_PHASE", "MIXED"], Optional[Phase]]:
    if not out_meters:
        return "MIXED", None
    phase_counts = Counter(m.phase for m in out_meters if m.phase in {"R", "Y", "B"})
    total_sp = sum(phase_counts.values())
    if total_sp == 0:
        return "THREE_PHASE", "3P"
    top_phase, top_count = phase_counts.most_common(1)[0]
    share = top_count / total_sp
    if share >= 0.80 and total_sp >= 3:
        return "SINGLE_PHASE", top_phase  # type: ignore[return-value]
    if len([p for p, c in phase_counts.items() if c >= max(2, int(0.15 * total_sp))]) >= 3:
        return "THREE_PHASE", None
    return "MIXED", top_phase if share >= 0.55 else None  # type: ignore[return-value]


def _is_section_faulted(
    sec_meters: list[SmartMeter],
    meter_status: dict[str, str],
    active_alarm_nodes: set[str],
    node_id: str,
    min_out_count: int,
) -> bool:
    out_meters = [m for m in sec_meters if meter_status.get(m.id) == "POWER_OUT"]
    if not out_meters:
        return False
    if node_id in active_alarm_nodes:
        return True
    known = [m for m in sec_meters if meter_status.get(m.id) in {"POWER_OUT", "HEALTHY"}]
    out_count = len(out_meters)
    if out_count >= min_out_count and (not known or out_count / len(known) >= 0.18):
        return True
    # Check single-phase concentration so a small single-phase outage still triggers
    for ph in ("R", "Y", "B"):
        ph_out = sum(1 for m in out_meters if m.phase == ph)
        ph_known = sum(1 for m in known if m.phase == ph)
        if ph_out >= 3 and ph_known > 0 and (ph_out / ph_known) >= 0.55:
            return True
    return False


def _node_has_majority_outage(
    node_id: str,
    graph: GridGraphEngine,
    faulted_sections: set[str],
    sections_under_node: dict[str, set[str]],
) -> bool:
    secs = sections_under_node.get(node_id, set())
    if not secs:
        return False
    hit = len(secs & faulted_sections)
    # Require >= 60% of downstream LT sections faulted to treat an internal node as a unified fault
    return hit / len(secs) >= 0.60


def _score_candidate_edge(
    recall: float,
    precision: float,
    telemetry_consistency: float,
    protection_support: float,
    depth_norm: float,
    weights: tuple[float, float, float],
) -> tuple[float, float]:
    cpp = get_cpp_module()
    if cpp is not None and hasattr(cpp, "score_candidate"):
        raw = float(
            cpp.score_candidate(
                recall,
                precision,
                telemetry_consistency,
                protection_support,
                depth_norm,
                weights[0],
                weights[1],
                weights[2],
            )
        )
    else:
        f1 = (2.0 * recall * precision / (recall + precision)) if (recall + precision) > 0 else 0.0
        raw = (
            weights[0] * f1
            + weights[1] * telemetry_consistency
            + weights[2] * protection_support
            + 0.025 * depth_norm  # specificity tie-breaker favoring deeper section
        )
    f1_val = (2.0 * recall * precision / (recall + precision)) if (recall + precision) > 0 else 0.0
    return f1_val, raw


def localize_outages(
    graph: GridGraphEngine,
    meters: list[SmartMeter],
    meter_status: dict[str, str],
    protection_alarms: set[str],
    voltage_sag_nodes: set[str] | None = None,
    weights: LocalisationWeights | None = None,
    min_out_count: int = 3,
    top_k: int = 5,
) -> list[OutageClusterResult]:
    """
    Detect and localize one or more outage clusters across the active radial forest.

    Key design upgrades over naive proportion scoring:
      1. Penalizes healthy downstream meters via F1(Recall, Precision) so ancestors don't beat
         the true faulted section.
      2. Excludes COMM_LOSS / PREPAID_DISCONNECT meters from healthy contradiction (unknown != OK)
         while honestly reducing telemetry confidence when silent ratio is high.
      3. Detects single-phase faults (R/Y/B) and evaluates purity within the affected phase.
      4. Splits simultaneous faults (cross-feeder or healthy-separated same-feeder branches)
         into distinct clusters instead of blaming the substation.
      5. Uses Binary-Lifting LCA + specificity tie-breaking + protection evidence.
    """
    sag_nodes = voltage_sag_nodes or set()
    w = (weights or LocalisationWeights()).normalized()

    meters_by_node: dict[str, list[SmartMeter]] = defaultdict(list)
    for m in meters:
        meters_by_node[m.network_node_id].append(m)

    # Identify nodes touched by protection alarms
    alarm_target_nodes: set[str] = set()
    for eid in protection_alarms:
        ch = graph.edge_child_node(eid)
        if ch:
            alarm_target_nodes.add(ch)

    # Precompute which LT section nodes lie under each energized tree node
    section_node_ids = {
        nid for nid, node in graph.nodes.items() if node.node_type == "SECTION_LOAD" and nid in graph.root_of
    }
    sections_under_node: dict[str, set[str]] = defaultdict(set)
    for sn in section_node_ids:
        cur: Optional[str] = sn
        while cur is not None:
            sections_under_node[cur].add(sn)
            cur = graph.parent.get(cur)

    # 1. Filter to faulted LT sections (avoids random 1-meter stray noise creating false incidents)
    faulted_sections: set[str] = set()
    for sn in section_node_ids:
        if _is_section_faulted(meters_by_node[sn], meter_status, alarm_target_nodes, sn, min_out_count):
            faulted_sections.add(sn)

    # Also capture a tripped breaker/trunk edge even if zero meters have reported yet
    if not faulted_sections and not alarm_target_nodes:
        return []

    # 2. Split faulted sections into cohesive outage clusters using tree boundary checks
    #    Walk up from each faulted section while its parent has >= 60% of downstream sections faulted.
    cluster_groups: dict[str, set[str]] = defaultdict(set)
    for sn in sorted(faulted_sections):
        anchor = sn
        cur = graph.parent.get(sn)
        while cur is not None and graph.nodes[cur].node_type != "SUBSTATION":
            if _node_has_majority_outage(cur, graph, faulted_sections, sections_under_node):
                anchor = cur
                cur = graph.parent.get(cur)
            else:
                break
        cluster_groups[anchor].add(sn)

    # Also ensure an unclustered protection trip with downstream meters out gets its own cluster
    for eid in sorted(protection_alarms):
        ch = graph.edge_child_node(eid)
        if not ch:
            continue
        if any(ch == a or graph.is_ancestor(ch, a) or graph.is_ancestor(a, ch) for a in cluster_groups):
            continue
        ds_secs = sections_under_node.get(ch, set())
        out_ds = sum(
            1
            for sn in ds_secs
            for m in meters_by_node[sn]
            if meter_status.get(m.id) == "POWER_OUT"
        )
        if ds_secs and (out_ds > 0 or graph.edges[eid].edge_type in {"BREAKER", "TRANSFORMER"}):
            cluster_groups[ch].update(ds_secs)

    # Precompute meter stats per tree node in O(N + M) for fast candidate scoring
    node_meters_total: dict[str, list[SmartMeter]] = defaultdict(list)
    for sn in section_node_ids:
        cur = sn
        ms = meters_by_node[sn]
        while cur is not None:
            node_meters_total[cur].extend(ms)
            cur = graph.parent.get(cur)

    results: list[OutageClusterResult] = []
    for anchor_node, sec_set in sorted(cluster_groups.items()):
        cluster_out_meters = [
            m for sn in sorted(sec_set) for m in meters_by_node[sn] if meter_status.get(m.id) == "POWER_OUT"
        ]
        # Fallback for relay-only alarm before meters arrive
        if not cluster_out_meters and anchor_node not in alarm_target_nodes:
            continue

        fault_scope, dominant_phase = _classify_fault_scope(cluster_out_meters)
        # If single-phase fault, score against same-phase meters so healthy Y/B phases don't penalize purity
        eval_phase: Optional[str] = dominant_phase if fault_scope == "SINGLE_PHASE" and dominant_phase in {"R", "Y", "B"} else None

        active_meter_nodes = sorted({m.network_node_id for m in cluster_out_meters}) if cluster_out_meters else sorted(sec_set)
        lca_node_id = graph.lca_many(active_meter_nodes) or anchor_node
        lca_node = graph.nodes[lca_node_id]
        feeder_id = graph.effective_feeder.get(anchor_node) or lca_node.feeder_id or "UNKNOWN"

        # Restrict candidate edges to the feeder subtree rooted at the substation child (plus ancestors of anchor)
        # This keeps ranking fast and avoids scoring unrelated feeders.
        candidate_edge_ids: set[str] = set()
        # Walk down from anchor's parent (if not substation) and up to breaker
        cur = anchor_node
        while cur is not None and graph.nodes[cur].node_type != "SUBSTATION":
            pe = graph.parent_edge.get(cur)
            if pe and pe in graph.active_tree_edges:
                candidate_edge_ids.add(pe)
            cur = graph.parent.get(cur)
        # Include edges inside anchor subtree (in case partial section/child is sharper)
        stack = [anchor_node]
        while stack:
            u = stack.pop()
            for ch in graph.children[u]:
                pe = graph.parent_edge.get(ch)
                if pe and pe in graph.active_tree_edges:
                    candidate_edge_ids.add(pe)
                stack.append(ch)
        # Also include sibling edges under LCA if LCA is not substation
        if lca_node.node_type != "SUBSTATION":
            for ch in graph.children[lca_node_id]:
                pe = graph.parent_edge.get(ch)
                if pe and pe in graph.active_tree_edges:
                    candidate_edge_ids.add(pe)

        cluster_out_set = {m.id for m in cluster_out_meters}
        total_cluster_out = len(cluster_out_set)

        scored_rows: list[tuple[float, FaultCandidateOut]] = []
        for eid in sorted(candidate_edge_ids):
            edge = graph.edges[eid]
            ch = graph.edge_child_node(eid)
            if ch is None:
                continue
            ds_meters = node_meters_total.get(ch, [])
            if not ds_meters:
                continue

            if eval_phase:
                scoped_ds = [m for m in ds_meters if m.phase == eval_phase]
                scoped_out_total = max(1, sum(1 for m in cluster_out_meters if m.phase == eval_phase))
                out_down = sum(1 for m in scoped_ds if m.id in cluster_out_set)
                ok_down = sum(1 for m in scoped_ds if meter_status.get(m.id) == "HEALTHY")
                silent_down = sum(
                    1 for m in scoped_ds if meter_status.get(m.id) in {"COMM_LOSS", "PREPAID_DISCONNECT"}
                )
                denom_ds = max(1, len(scoped_ds))
                recall = out_down / scoped_out_total
            else:
                out_down = sum(1 for m in ds_meters if m.id in cluster_out_set)
                ok_down = sum(1 for m in ds_meters if meter_status.get(m.id) == "HEALTHY")
                silent_down = sum(
                    1 for m in ds_meters if meter_status.get(m.id) in {"COMM_LOSS", "PREPAID_DISCONNECT"}
                )
                denom_ds = max(1, len(ds_meters))
                recall = (out_down / total_cluster_out) if total_cluster_out > 0 else 0.0

            known_down = out_down + ok_down
            precision = (out_down / known_down) if known_down > 0 else (1.0 if eid in protection_alarms else 0.0)
            silent_ratio = silent_down / denom_ds

            # Telemetry consistency favors edges with clear signal and low comms-loss ambiguity
            if eid in protection_alarms and total_cluster_out == 0:
                telemetry_consistency = 0.70
            else:
                telemetry_consistency = precision * (1.0 - 0.55 * silent_ratio)

            if eid in protection_alarms:
                protection_support = 1.0
            elif ch in sag_nodes or edge.source_node in sag_nodes:
                protection_support = 0.55
            else:
                # Weak implicit support for non-alarmed structural candidates so scores don't collapse when no relay exists
                protection_support = 0.25 if edge.edge_type in {"LT_SECTION", "TRANSFORMER"} else 0.15

            depth_norm = graph.depth.get(ch, 1) / max(1, graph.max_depth)
            f1_val, raw_score = _score_candidate_edge(
                recall=recall,
                precision=precision,
                telemetry_consistency=telemetry_consistency,
                protection_support=protection_support,
                depth_norm=depth_norm,
                weights=w,
            )

            # Build plain-English evidence list for operator explainability
            reasons: list[str] = []
            if total_cluster_out > 0:
                reasons.append(
                    f"Covers {out_down}/{total_cluster_out if not eval_phase else scoped_out_total} reported outage meters"
                    + (f" on {eval_phase}-phase" if eval_phase else "")
                    + f" (recall {recall * 100:.0f}%)."
                )
            if ok_down == 0 and out_down > 0:
                reasons.append("No contradictory healthy meters downstream (100% purity).")
            elif ok_down > 0:
                reasons.append(f"{ok_down} healthy meter(s) downstream reduce specificity (purity {precision * 100:.0f}%).")
            if silent_down > 0:
                reasons.append(f"{silent_down} meter(s) in COMM_LOSS/silent state — treated as unknown, not healthy.")
            if eid in protection_alarms:
                reasons.append("Direct protection relay / breaker trip alarm recorded on this edge.")
            elif ch in sag_nodes or edge.source_node in sag_nodes:
                reasons.append("Voltage sag telemetry detected adjacent to this section.")
            if ch == anchor_node:
                reasons.append("Deepest common upstream section covering the outage cluster (minimal blast radius).")

            target_area = graph.nodes[ch].area_name
            breakdown = ScoreBreakdownOut(
                recall=round(recall, 4),
                precision=round(precision, 4),
                f1_topology=round(f1_val, 4),
                telemetry_consistency=round(telemetry_consistency, 4),
                protection_support=round(protection_support, 4),
                depth_norm=round(depth_norm, 4),
                silent_ratio=round(silent_ratio, 4),
                out_downstream=out_down,
                healthy_downstream=ok_down,
                silent_downstream=silent_down,
                total_cluster_out=total_cluster_out,
            )
            scored_rows.append(
                (
                    raw_score,
                    FaultCandidateOut(
                        edge_id=eid,
                        edge_label=edge.label,
                        feeder_id=edge.feeder_id,
                        source_node=edge.source_node,
                        target_node=edge.target_node,
                        area_name=target_area,
                        confidence_score=0.0,
                        raw_score=round(raw_score, 4),
                        rank=0,
                        breakdown=breakdown,
                        reasons=reasons,
                    ),
                )
            )

        if not scored_rows:
            continue

        scored_rows.sort(key=lambda item: (item[0], item[1].breakdown.depth_norm), reverse=True)
        top_rows = scored_rows[:top_k]

        # Convert raw scores to calibrated confidence:
        #   combines absolute quality (raw_score) with separation vs runner-up (softmax margin)
        #   and discounts honestly when comms loss is severe.
        exps = [math.exp(7.5 * (r[0] - top_rows[0][0])) for r in top_rows]
        exp_sum = sum(exps) or 1.0
        for idx, ((raw, cand), ex) in enumerate(zip(top_rows, exps), start=1):
            rel_prob = ex / exp_sum
            abs_quality = max(0.0, min(1.0, raw / 1.0))
            silent_penalty = 1.0 - 0.35 * cand.breakdown.silent_ratio
            calibrated = round(max(0.01, min(0.99, (0.55 * abs_quality + 0.45 * rel_prob) * silent_penalty)), 3)
            cand.rank = idx
            cand.confidence_score = calibrated

        candidates = [c for _, c in top_rows]
        top_cand = candidates[0]
        top_conf = top_cand.confidence_score
        gap = (top_cand.raw_score - candidates[1].raw_score) if len(candidates) > 1 else 0.50

        uncertainty_note: Optional[str] = None
        if top_cand.breakdown.silent_ratio >= 0.25:
            uncertainty_note = (
                f"High silent-meter rate ({top_cand.breakdown.silent_ratio * 100:.0f}% COMM_LOSS) "
                "downstream; field inspection advised before switching."
            )
        elif gap < 0.06 and len(candidates) > 1:
            uncertainty_note = (
                f"Close scores between #{1} ({top_cand.edge_label}) and #{2} ({candidates[1].edge_label}); "
                "verify relay indication."
            )

        if top_conf >= 0.72 and uncertainty_note is None:
            conf_label: Literal["HIGH", "MEDIUM", "LOW"] = "HIGH"
        elif top_conf >= 0.45:
            conf_label = "MEDIUM"
        else:
            conf_label = "LOW"

        affected_areas = sorted({m.customer_area for m in cluster_out_meters}) or sorted(
            {graph.nodes[sn].area_name for sn in sec_set}
        )
        affected_critical_count = sum(
            1 for m in cluster_out_meters if m.priority_tier in {"HOSPITAL", "WATER_PUMP"}
        )

        # Stable dedup key anchored on feeder + sorted faulted sections (or anchor edge) so bursts update the same incident
        sec_sig = ",".join(sorted(sec_set)[:4])
        if len(sec_set) > 4:
            sec_sig = f"{sec_sig}+{len(sec_set) - 4}"
        cluster_key = f"{feeder_id}:{anchor_node}:{fault_scope}:{eval_phase or 'ALL'}:{sec_sig}"

        results.append(
            OutageClusterResult(
                cluster_key=cluster_key,
                feeder_id=feeder_id,
                fault_scope=fault_scope,
                dominant_phase=dominant_phase,
                affected_meter_ids=sorted(cluster_out_set),
                affected_critical_count=affected_critical_count,
                affected_areas=affected_areas,
                lca_node_id=lca_node_id,
                lca_node_label=lca_node.label,
                candidates=candidates,
                confidence_label=conf_label,
                top_confidence=top_conf,
                uncertainty_note=uncertainty_note,
            )
        )

    # Highest critical count & affected meter count first
    results.sort(key=lambda r: (r.affected_critical_count, len(r.affected_meter_ids), r.top_confidence), reverse=True)
    return results
