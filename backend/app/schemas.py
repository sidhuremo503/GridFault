from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

NodeType = Literal["SUBSTATION", "FEEDER_BREAKER", "JUNCTION", "TRANSFORMER", "SECTION_LOAD"]
EdgeType = Literal["FEEDER_LINE", "BREAKER", "TRANSFORMER", "LT_SECTION", "TIE_SWITCH"]
SwitchState = Literal["CLOSED", "OPEN"]
MeterStatus = Literal["HEALTHY", "POWER_OUT", "COMM_LOSS", "PREPAID_DISCONNECT"]
Phase = Literal["R", "Y", "B", "3P"]
PriorityTier = Literal["HOSPITAL", "WATER_PUMP", "COMMERCIAL", "RESIDENTIAL"]
EventType = Literal[
    "LAST_GASP",
    "POWER_OUT",
    "VOLTAGE_OK",
    "VOLTAGE_SAG",
    "COMM_LOSS",
    "PREPAID_DISCONNECT",
    "PROTECTION_TRIP",
    "BREAKER_OPEN",
    "BREAKER_CLOSED",
    "RESTORED",
    "CUSTOMER_REPORT",
]
IncidentStatus = Literal["OPEN", "ACKNOWLEDGED", "ASSIGNED", "IN_PROGRESS", "RESOLVED"]
IncidentPriority = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]


class SubstationOut(BaseModel):
    id: str
    name: str
    code: str
    voltage_kv: float
    lat: float
    lng: float


class FeederOut(BaseModel):
    id: str
    substation_id: str
    name: str
    color: str


class TransformerOut(BaseModel):
    id: str
    feeder_id: str
    node_id: str
    name: str
    capacity_kva: int
    lat: float
    lng: float


class NetworkNodeOut(BaseModel):
    id: str
    label: str
    node_type: NodeType
    feeder_id: Optional[str] = None
    area_name: str
    lat: float
    lng: float
    meter_count: int = 0
    out_count: int = 0
    healthy_count: int = 0
    comm_loss_count: int = 0
    critical_loads: int = 0


class NetworkEdgeOut(BaseModel):
    id: str
    label: str
    source_node: str
    target_node: str
    feeder_id: str
    edge_type: EdgeType
    switch_state: SwitchState
    length_m: float
    protection_alarm: bool = False
    is_active_tree_edge: bool = True


class CrewDepotOut(BaseModel):
    id: str
    team_name: str
    zone: str
    lat: float
    lng: float
    road_node_id: str
    availability: Literal["AVAILABLE", "DISPATCHED", "BUSY"]
    current_incident_id: Optional[str] = None


class TopologySummaryOut(BaseModel):
    topology_version_id: int
    city_label: str
    data_notice: str
    substations: list[SubstationOut]
    feeders: list[FeederOut]
    transformers: list[TransformerOut]
    nodes: list[NetworkNodeOut]
    edges: list[NetworkEdgeOut]
    teams: list[CrewDepotOut]
    total_meters: int
    engine_backend: str


class MeterStatusSummaryOut(BaseModel):
    total_meters: int
    healthy: int
    power_out: int
    comm_loss: int
    prepaid_disconnect: int
    critical_out: int
    active_incidents: int
    topology_version_id: int
    engine_backend: str
    recent_events_per_min: float


class TelemetryEventIn(BaseModel):
    event_id: str = Field(..., min_length=3, max_length=120)
    event_type: EventType
    meter_id: Optional[str] = None
    edge_id: Optional[str] = None
    node_id: Optional[str] = None
    voltage_v: Optional[float] = Field(default=None, ge=0, le=700)
    phase: Optional[Phase] = None
    source: Literal["SMART_METER", "PROTECTION_RELAY", "CUSTOMER_APP", "SIMULATOR"] = "SMART_METER"
    timestamp: Optional[datetime] = None


class BatchEventsIn(BaseModel):
    events: list[TelemetryEventIn] = Field(..., min_length=1, max_length=5000)


class IngestResultOut(BaseModel):
    accepted: int
    duplicates_ignored: int
    rejected: int
    events_processed: int
    active_incidents: int
    processing_ms: float
    bus_backend: str


class ScoreBreakdownOut(BaseModel):
    recall: float
    precision: float
    f1_topology: float
    telemetry_consistency: float
    protection_support: float
    depth_norm: float
    silent_ratio: float
    out_downstream: int
    healthy_downstream: int
    silent_downstream: int
    total_cluster_out: int


class FaultCandidateOut(BaseModel):
    edge_id: str
    edge_label: str
    feeder_id: str
    source_node: str
    target_node: str
    area_name: str
    confidence_score: float
    raw_score: float
    rank: int
    breakdown: ScoreBreakdownOut
    reasons: list[str]


class IncidentTimelineEntry(BaseModel):
    timestamp: str
    action: str
    detail: str
    actor: str


class RouteOptionOut(BaseModel):
    team_id: str
    team_name: str
    availability: str
    distance_km: float
    eta_minutes: float
    route_coords: list[list[float]]


class IncidentOut(BaseModel):
    id: str
    dedup_key: str
    topology_version_id: int
    feeder_id: str
    feeder_name: str
    status: IncidentStatus
    priority: IncidentPriority
    fault_scope: Literal["THREE_PHASE", "SINGLE_PHASE", "MIXED"]
    dominant_phase: Optional[Phase] = None
    affected_meter_count: int
    affected_critical_count: int
    affected_areas: list[str]
    lca_node_id: str
    lca_node_label: str
    confidence_label: Literal["HIGH", "MEDIUM", "LOW"]
    top_confidence: float
    uncertainty_note: Optional[str] = None
    candidates: list[FaultCandidateOut]
    assigned_team_id: Optional[str] = None
    assigned_team_name: Optional[str] = None
    dispatch_route: Optional[RouteOptionOut] = None
    recommended_routes: list[RouteOptionOut] = Field(default_factory=list)
    opened_at: str
    updated_at: str
    acknowledged_at: Optional[str] = None
    resolved_at: Optional[str] = None
    timeline: list[IncidentTimelineEntry] = Field(default_factory=list)


class AssignTeamIn(BaseModel):
    team_id: Optional[str] = None  # If omitted, auto-picks best available crew via Dijkstra


class UpdateIncidentStatusIn(BaseModel):
    status: Literal["ACKNOWLEDGED", "IN_PROGRESS", "RESOLVED"]
    note: Optional[str] = None


class SwitchToggleIn(BaseModel):
    switch_state: SwitchState


class SimulationScenarioIn(BaseModel):
    scenario: Literal[
        "SECTION_FAULT",
        "TRANSFORMER_FAULT",
        "FEEDER_TRIP",
        "SINGLE_PHASE_FAULT",
        "COMMS_LOSS_STORM",
        "CONCURRENT_FAULTS",
        "NOISY_SECTION_FAULT",
    ]
    feeder_id: Optional[str] = None
    target_edge_id: Optional[str] = None
    target_phase: Optional[Phase] = "R"
    comm_loss_rate: float = Field(default=0.10, ge=0.0, le=0.50)
    false_alarm_rate: float = Field(default=0.02, ge=0.0, le=0.20)
    seed: Optional[int] = None


class SimulationResultOut(BaseModel):
    scenario: str
    ground_truth_edges: list[str]
    injected_events: int
    ingest_result: IngestResultOut
    incidents: list[IncidentOut]
    hit_top1: Optional[bool] = None
    hit_top3: Optional[bool] = None
    note: str


class WeightConfigIn(BaseModel):
    w_topology: float = Field(default=0.60, ge=0.0, le=1.0)
    w_telemetry: float = Field(default=0.20, ge=0.0, le=1.0)
    w_protection: float = Field(default=0.20, ge=0.0, le=1.0)


class EvalRunIn(BaseModel):
    scenarios_per_noise: int = Field(default=40, ge=10, le=200)
    noise_levels: list[float] = Field(default_factory=lambda: [0.0, 0.10, 0.20])
    false_alarm_rate: float = Field(default=0.02, ge=0.0, le=0.15)
    seed: int = 123
    weights: Optional[WeightConfigIn] = None


class EvalNoiseBucketOut(BaseModel):
    comm_loss_rate: float
    total_scenarios: int
    top1_accuracy: float
    top3_accuracy: float
    mrr: float
    avg_confidence_hit: float
    avg_confidence_miss: float
    false_positive_incidents: int
    avg_localize_ms: float
    p95_localize_ms: float


class EvalReportOut(BaseModel):
    engine_backend: str
    grid_nodes: int
    grid_edges: int
    total_meters: int
    weights: WeightConfigIn
    buckets: list[EvalNoiseBucketOut]
    per_type_top1: dict[str, float]
    total_runtime_ms: float


class MeterEventRecordOut(BaseModel):
    event_id: str
    event_type: str
    meter_id: Optional[str] = None
    edge_id: Optional[str] = None
    node_id: Optional[str] = None
    phase: Optional[str] = None
    voltage_v: Optional[float] = None
    source: str
    timestamp: str
