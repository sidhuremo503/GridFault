import type {
  EvalReport,
  Incident,
  MeterStatusSummary,
  SampleMeter,
  SimulationResult,
  SwitchState,
  TelemetryEventRecord,
  TopologySummary,
} from "./types";

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${txt}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getTopology: () => req<TopologySummary>("/api/topology"),
  getSummary: () => req<MeterStatusSummary>("/api/summary"),
  getIncidents: (status = "ALL") => req<Incident[]>(`/api/incidents?status=${status}`),
  getRecentEvents: (limit = 60) => req<TelemetryEventRecord[]>(`/api/events/recent?limit=${limit}`),
  getSampleMeters: (nodeId?: string, limit = 60) =>
    req<SampleMeter[]>(
      `/api/meters/sample?limit=${limit}${nodeId ? `&node_id=${encodeURIComponent(nodeId)}` : ""}`
    ),
  simulate: (payload: {
    scenario: string;
    comm_loss_rate?: number;
    false_alarm_rate?: number;
    target_phase?: string;
    feeder_id?: string;
  }) =>
    req<SimulationResult>("/api/simulate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  resetGrid: () => req<MeterStatusSummary>("/api/reset", { method: "POST" }),
  assignTeam: (incidentId: string, teamId?: string) =>
    req<Incident>(`/api/incidents/${incidentId}/assign`, {
      method: "POST",
      body: JSON.stringify({ team_id: teamId ?? null }),
    }),
  updateIncidentStatus: (incidentId: string, status: "ACKNOWLEDGED" | "IN_PROGRESS" | "RESOLVED", note?: string) =>
    req<Incident>(`/api/incidents/${incidentId}/status`, {
      method: "POST",
      body: JSON.stringify({ status, note }),
    }),
  toggleSwitch: (edgeId: string, switchState: SwitchState) =>
    req<TopologySummary>(`/api/topology/switches/${edgeId}`, {
      method: "POST",
      body: JSON.stringify({ switch_state: switchState }),
    }),
  evaluate: (payload: {
    scenarios_per_noise: number;
    noise_levels: number[];
    false_alarm_rate: number;
    weights: { w_topology: number; w_telemetry: number; w_protection: number };
  }) =>
    req<EvalReport>("/api/evaluate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
