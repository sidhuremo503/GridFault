import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Navigation,
  ShieldCheck,
  Truck,
} from "lucide-react";
import React from "react";
import type { Incident, TelemetryEventRecord } from "../types";

interface IncidentsViewProps {
  incidents: Incident[];
  recentEvents: TelemetryEventRecord[];
  selectedIncident: Incident | null;
  busy: boolean;
  onSelectIncident: (id: string) => void;
  onAssignTeam: (incidentId: string, teamId?: string) => void;
  onUpdateStatus: (incidentId: string, status: "ACKNOWLEDGED" | "IN_PROGRESS" | "RESOLVED") => void;
  onShowOnMap: (incidentId: string) => void;
}

export const IncidentsView: React.FC<IncidentsViewProps> = ({
  incidents,
  recentEvents,
  selectedIncident,
  busy,
  onSelectIncident,
  onAssignTeam,
  onUpdateStatus,
  onShowOnMap,
}) => {
  const active = incidents.filter((i) => i.status !== "RESOLVED");
  const history = incidents.filter((i) => i.status === "RESOLVED");

  return (
    <div className="gf-body">
      {/* Active Incidents Hero Section */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div className="gf-card-title" style={{ fontSize: 16 }}>
          <AlertTriangle size={18} color="#ef4444" /> Active Incidents ({active.length})
        </div>
      </div>

      {active.length === 0 ? (
        <div className="gf-card" style={{ display: "flex", alignItems: "center", gap: 14, padding: "22px 24px" }}>
          <div className="gf-kpi-icon emerald"><CheckCircle2 size={22} /></div>
          <div>
            <div style={{ fontSize: 15, fontWeight: 650 }}>No Active Incidents</div>
            <div style={{ color: "#9fb0c9", marginTop: 2 }}>
              All feeders are operating normally. Trigger a fault from <strong>Simulate Fault</strong> in the top bar to see live detection and candidate ranking.
            </div>
          </div>
        </div>
      ) : (
        active.map((inc) => (
          <div key={inc.id} className="gf-inc-hero">
            <div className="gf-inc-alert-icon">
              <AlertTriangle size={24} />
            </div>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <span className="mono" style={{ fontSize: 15.5, fontWeight: 700, color: "#fff" }}>
                  {inc.id}
                </span>
                <span className="gf-pill rose">{inc.status}</span>
                <span className={`gf-pill ${inc.priority === "CRITICAL" ? "rose" : inc.priority === "HIGH" ? "amber" : "blue"}`}>
                  {inc.priority}
                </span>
                {inc.fault_scope === "SINGLE_PHASE" && (
                  <span className="gf-pill violet">1-PHASE ({inc.dominant_phase})</span>
                )}
              </div>
              <div style={{ fontSize: 13, color: "#e2e8f0", marginTop: 5 }}>
                Possible fault in <strong>{inc.candidates[0]?.edge_label ?? inc.lca_node_label}</strong>
              </div>
              <div className="mono" style={{ fontSize: 11.2, color: "#fca5a5", marginTop: 3 }}>
                Detected: {new Date(inc.opened_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                {" · "}Confidence: {Math.round(inc.top_confidence * 100)}% ({inc.confidence_label})
              </div>
            </div>
            <div>
              <div style={{ fontSize: 11, color: "#9fb0c9" }}>Affected Areas</div>
              <div className="mono" style={{ fontSize: 19, fontWeight: 700, color: "#fff", marginTop: 2 }}>
                ~{inc.affected_meter_count} Meters
              </div>
              <div style={{ fontSize: 11.2, color: "#cbd5e1", marginTop: 2 }}>
                {inc.affected_critical_count > 0 ? `★ ${inc.affected_critical_count} critical load(s) · ` : ""}
                {inc.affected_areas.slice(0, 2).join(", ")}
              </div>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", justifyContent: "flex-end" }}>
              <button className="gf-btn sm" onClick={() => onShowOnMap(inc.id)}>
                View Map
              </button>
              <button className="gf-btn primary sm" onClick={() => onSelectIncident(inc.id)}>
                View Details <ArrowRight size={13} />
              </button>
            </div>
          </div>
        ))
      )}

      {/* Selected Incident Deep Explainability & Dispatch Panel */}
      {selectedIncident && (
        <div className="gf-grid-2">
          <div className="gf-card">
            <div className="gf-card-head">
              <div className="gf-card-title">
                Ranked Candidate Sections — <span className="mono">{selectedIncident.id}</span>
              </div>
              <div style={{ display: "flex", gap: 6 }}>
                {selectedIncident.status === "OPEN" && (
                  <button className="gf-btn sm" disabled={busy} onClick={() => onUpdateStatus(selectedIncident.id, "ACKNOWLEDGED")}>
                    <ShieldCheck size={12} /> Acknowledge
                  </button>
                )}
                {selectedIncident.status !== "RESOLVED" && (
                  <button className="gf-btn success sm" disabled={busy} onClick={() => onUpdateStatus(selectedIncident.id, "RESOLVED")}>
                    <CheckCircle2 size={12} /> Resolve
                  </button>
                )}
              </div>
            </div>

            {selectedIncident.uncertainty_note && (
              <div
                style={{
                  marginBottom: 10,
                  padding: "8px 10px",
                  borderRadius: 9,
                  background: "rgba(245,158,11,0.12)",
                  border: "1px solid rgba(245,158,11,0.38)",
                  color: "#fde68a",
                  fontSize: 11.5,
                }}
              >
                {selectedIncident.uncertainty_note}
              </div>
            )}

            {selectedIncident.candidates.map((c) => (
              <div key={c.edge_id} className={`gf-cand-card ${c.rank === 1 ? "top" : ""}`}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span className={`gf-pill mono ${c.rank === 1 ? "rose" : "amber"}`}>#{c.rank}</span>
                    <strong>{c.edge_label}</strong>
                  </div>
                  <span className="mono" style={{ fontWeight: 700, fontSize: 13 }}>
                    {Math.round(c.confidence_score * 100)}%
                  </span>
                </div>
                <div className="gf-bar-track" style={{ height: 6, marginTop: 8 }}>
                  <div
                    className="gf-bar-fill"
                    style={{
                      width: `${Math.round(c.confidence_score * 100)}%`,
                      background: c.rank === 1 ? "#ef4444" : "#f59e0b",
                    }}
                  />
                </div>
                <div className="gf-metric-strip">
                  <div className="gf-metric-box">
                    <div className="k">Recall</div>
                    <div className="v">{Math.round(c.breakdown.recall * 100)}%</div>
                  </div>
                  <div className="gf-metric-box">
                    <div className="k">Purity</div>
                    <div className="v">{Math.round(c.breakdown.precision * 100)}%</div>
                  </div>
                  <div className="gf-metric-box">
                    <div className="k">F1 Score</div>
                    <div className="v">{c.breakdown.f1_topology.toFixed(2)}</div>
                  </div>
                  <div className="gf-metric-box">
                    <div className="k">Out/OK/Sil</div>
                    <div className="v" style={{ fontSize: 11 }}>
                      {c.breakdown.out_downstream}/{c.breakdown.healthy_downstream}/{c.breakdown.silent_downstream}
                    </div>
                  </div>
                </div>
                <ul style={{ margin: "8px 0 0", paddingLeft: 17, color: "#9fb0c9", fontSize: 11.4, lineHeight: 1.45 }}>
                  {c.reasons.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div className="gf-card">
              <div className="gf-card-head">
                <div className="gf-card-title">
                  <Navigation size={15} color="#38bdf8" /> Crew Dispatch (Dijkstra ETA)
                </div>
                {selectedIncident.status !== "RESOLVED" && (
                  <button className="gf-btn primary sm" disabled={busy} onClick={() => onAssignTeam(selectedIncident.id)}>
                    <Truck size={12} /> Auto-Dispatch
                  </button>
                )}
              </div>
              {selectedIncident.recommended_routes.slice(0, 4).map((rt) => {
                const assigned = selectedIncident.assigned_team_id === rt.team_id;
                return (
                  <div
                    key={rt.team_id}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      padding: "9px 11px",
                      borderRadius: 10,
                      marginBottom: 8,
                      background: assigned ? "rgba(56,189,248,0.1)" : "rgba(17,32,61,0.55)",
                      border: `1px solid ${assigned ? "rgba(56,189,248,0.45)" : "rgba(148,163,184,0.12)"}`,
                    }}
                  >
                    <div>
                      <div style={{ fontWeight: 600 }}>
                        {rt.team_name} {assigned && <span className="gf-pill blue" style={{ marginLeft: 4 }}>Assigned</span>}
                      </div>
                      <div className="mono" style={{ fontSize: 11, color: "#9fb0c9", marginTop: 2 }}>
                        {rt.distance_km} km · ETA {rt.eta_minutes} min · {rt.availability}
                      </div>
                    </div>
                    {!assigned && selectedIncident.status !== "RESOLVED" && (
                      <button className="gf-btn sm" disabled={busy} onClick={() => onAssignTeam(selectedIncident.id, rt.team_id)}>
                        Dispatch
                      </button>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="gf-card">
              <div className="gf-card-head">
                <div className="gf-card-title">
                  <Clock size={15} color="#93c5fd" /> Audit Timeline
                </div>
              </div>
              <div className="gf-activity-list">
                {selectedIncident.timeline.map((t, i) => (
                  <div key={i} className="gf-activity-row">
                    <span className="gf-activity-dot" style={{ background: t.action === "RESOLVED" ? "#22c55e" : "#3b82f6" }} />
                    <span className="gf-activity-time">
                      {new Date(t.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false })}
                    </span>
                    <div>
                      <div className="gf-activity-title">{t.action}</div>
                      <div className="gf-activity-desc">{t.detail}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Incident History Table */}
      <div className="gf-card">
        <div className="gf-card-head">
          <div className="gf-card-title">Incident History</div>
          <span className="gf-pill">{history.length} resolved</span>
        </div>
        {history.length === 0 ? (
          <div style={{ color: "#9fb0c9", fontSize: 12.2 }}>No resolved incidents recorded yet.</div>
        ) : (
          <table className="gf-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Opened</th>
                <th>Location</th>
                <th>Status</th>
                <th>Meters</th>
                <th>Resolved At</th>
              </tr>
            </thead>
            <tbody>
              {history.map((h) => (
                <tr key={h.id} onClick={() => onSelectIncident(h.id)} style={{ cursor: "pointer" }}>
                  <td className="mono" style={{ fontWeight: 600 }}>{h.id}</td>
                  <td className="mono" style={{ color: "#9fb0c9" }}>{new Date(h.opened_at).toLocaleString([], { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" })}</td>
                  <td>{h.candidates[0]?.edge_label ?? h.lca_node_label}</td>
                  <td><span className="gf-pill emerald">Resolved</span></td>
                  <td className="mono">{h.affected_meter_count}</td>
                  <td className="mono" style={{ color: "#9fb0c9" }}>{h.resolved_at ? new Date(h.resolved_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Recent Telemetry Log */}
      <div className="gf-card">
        <div className="gf-card-head">
          <div className="gf-card-title">Recent Telemetry Stream (Idempotent Event Log)</div>
          <span className="gf-pill mono">{recentEvents.length} events</span>
        </div>
        <div style={{ overflowX: "auto" }}>
          <table className="gf-table">
            <thead>
              <tr>
                <th>Event ID</th>
                <th>Type</th>
                <th>Target</th>
                <th>Phase</th>
                <th>Voltage</th>
                <th>Source</th>
                <th>Time</th>
              </tr>
            </thead>
            <tbody className="mono" style={{ fontSize: 11.2 }}>
              {recentEvents.slice(0, 16).map((ev) => (
                <tr key={ev.event_id}>
                  <td style={{ color: "#9fb0c9" }}>{ev.event_id}</td>
                  <td>
                    <span
                      className={`gf-pill ${
                        ev.event_type === "LAST_GASP" || ev.event_type === "PROTECTION_TRIP" || ev.event_type === "POWER_OUT"
                          ? "rose"
                          : ev.event_type === "COMM_LOSS" || ev.event_type === "VOLTAGE_SAG"
                          ? "amber"
                          : "blue"
                      }`}
                    >
                      {ev.event_type}
                    </span>
                  </td>
                  <td>{ev.meter_id ?? ev.edge_id ?? ev.node_id ?? "—"}</td>
                  <td>{ev.phase ?? "—"}</td>
                  <td>{ev.voltage_v !== null ? `${ev.voltage_v}V` : "—"}</td>
                  <td>{ev.source}</td>
                  <td style={{ color: "#647896" }}>{new Date(ev.timestamp).toLocaleTimeString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
