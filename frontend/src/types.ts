export type NodeType = "SUBSTATION" | "FEEDER_BREAKER" | "JUNCTION" | "TRANSFORMER" | "SECTION_LOAD";
export type EdgeType = "FEEDER_LINE" | "BREAKER" | "TRANSFORMER" | "LT_SECTION" | "TIE_SWITCH";
export type SwitchState = "CLOSED" | "OPEN";
export type IncidentStatus = "OPEN" | "ACKNOWLEDGED" | "ASSIGNED" | "IN_PROGRESS" | "RESOLVED";
export type IncidentPriority = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";

export interface Substation {
  id: string;
  name: string;
  code: string;
  voltage_kv: number;
  lat: number;
  lng: number;
}

export interface Feeder {
  id: string;
  substation_id: string;
  name: string;
  color: string;
}

export interface NetworkNode {
  id: string;
  label: string;
  node_type: NodeType;
  feeder_id: string | null;
  area_name: string;
  lat: number;
  lng: number;
  meter_count: number;
  out_count: number;
  healthy_count: number;
  comm_loss_count: number;
  critical_loads: number;
}

export interface NetworkEdge {
  id: string;
  label: string;
  source_node: string;
  target_node: string;
  feeder_id: string;
  edge_type: EdgeType;
  switch_state: SwitchState;
  length_m: number;
  protection_alarm: boolean;
  is_active_tree_edge: boolean;
}

export interface CrewDepot {
  id: string;
  team_name: string;
  zone: string;
  lat: number;
  lng: number;
  road_node_id: string;
  availability: "AVAILABLE" | "DISPATCHED" | "BUSY";
  current_incident_id: string | null;
}

export interface TopologySummary {
  topology_version_id: number;
  city_label: string;
  data_notice: string;
  substations: Substation[];
  feeders: Feeder[];
  nodes: NetworkNode[];
  edges: NetworkEdge[];
  teams: CrewDepot[];
  total_meters: number;
  engine_backend: string;
}

export interface MeterStatusSummary {
  total_meters: number;
  healthy: number;
  power_out: number;
  comm_loss: number;
  prepaid_disconnect: number;
  critical_out: number;
  active_incidents: number;
  topology_version_id: number;
  engine_backend: string;
  recent_events_per_min: number;
}

export interface ScoreBreakdown {
  recall: number;
  precision: number;
  f1_topology: number;
  telemetry_consistency: number;
  protection_support: number;
  depth_norm: number;
  silent_ratio: number;
  out_downstream: number;
  healthy_downstream: number;
  silent_downstream: number;
  total_cluster_out: number;
}

export interface FaultCandidate {
  edge_id: string;
  edge_label: string;
  feeder_id: string;
  source_node: string;
  target_node: string;
  area_name: string;
  confidence_score: number;
  raw_score: number;
  rank: number;
  breakdown: ScoreBreakdown;
  reasons: string[];
}

export interface RouteOption {
  team_id: string;
  team_name: string;
  availability: string;
  distance_km: number;
  eta_minutes: number;
  route_coords: [number, number][];
}

export interface IncidentTimelineEntry {
  timestamp: string;
  action: string;
  detail: string;
  actor: string;
}

export interface Incident {
  id: string;
  dedup_key: string;
  topology_version_id: number;
  feeder_id: string;
  feeder_name: string;
  status: IncidentStatus;
  priority: IncidentPriority;
  fault_scope: "THREE_PHASE" | "SINGLE_PHASE" | "MIXED";
  dominant_phase: string | null;
  affected_meter_count: number;
  affected_critical_count: number;
  affected_areas: string[];
  lca_node_id: string;
  lca_node_label: string;
  confidence_label: "HIGH" | "MEDIUM" | "LOW";
  top_confidence: number;
  uncertainty_note: string | null;
  candidates: FaultCandidate[];
  assigned_team_id: string | null;
  assigned_team_name: string | null;
  dispatch_route: RouteOption | null;
  recommended_routes: RouteOption[];
  opened_at: string;
  updated_at: string;
  acknowledged_at: string | null;
  resolved_at: string | null;
  timeline: IncidentTimelineEntry[];
}

export interface IngestResult {
  accepted: number;
  duplicates_ignored: number;
  rejected: number;
  events_processed: number;
  active_incidents: number;
  processing_ms: number;
  bus_backend: string;
}

export interface SimulationResult {
  scenario: string;
  ground_truth_edges: string[];
  injected_events: number;
  ingest_result: IngestResult;
  incidents: Incident[];
  hit_top1: boolean | null;
  hit_top3: boolean | null;
  note: string;
}

export interface EvalNoiseBucket {
  comm_loss_rate: number;
  total_scenarios: number;
  top1_accuracy: number;
  top3_accuracy: number;
  mrr: number;
  avg_confidence_hit: number;
  avg_confidence_miss: number;
  false_positive_incidents: number;
  avg_localize_ms: number;
  p95_localize_ms: number;
}

export interface EvalReport {
  engine_backend: string;
  grid_nodes: number;
  grid_edges: number;
  total_meters: number;
  weights: {
    w_topology: number;
    w_telemetry: number;
    w_protection: number;
  };
  buckets: EvalNoiseBucket[];
  per_type_top1: Record<string, number>;
  total_runtime_ms: number;
}

export interface TelemetryEventRecord {
  event_id: string;
  event_type: string;
  meter_id: string | null;
  edge_id: string | null;
  node_id: string | null;
  phase: string | null;
  voltage_v: number | null;
  source: string;
  timestamp: string;
}

export interface SampleMeter {
  id: string;
  meter_number: string;
  network_node_id: string;
  customer_area: string;
  phase: string;
  priority_tier: string;
  status: string;
}
