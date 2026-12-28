import { Download, FileText, ToggleLeft, ToggleRight } from "lucide-react";
import React, { useState } from "react";
import type {
  EvalReport,
  Incident,
  MeterStatusSummary,
  NetworkEdge,
  TopologySummary,
} from "../types";

interface GeneratedReport {
  id: string;
  name: string;
  type: string;
  generatedAt: string;
  content: string;
}

interface ReportsViewProps {
  incidents: Incident[];
  summary: MeterStatusSummary;
  topology: TopologySummary;
  lastEval: EvalReport | null;
}

function downloadText(filename: string, content: string, mime = "text/csv;charset=utf-8") {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const ReportsView: React.FC<ReportsViewProps> = ({ incidents, summary, topology, lastEval }) => {
  const [reportType, setReportType] = useState<"Incident Report" | "Grid Health Summary" | "Benchmark CSV">("Incident Report");
  const [timeRange, setTimeRange] = useState("Last 30 Days");
  const [reports, setReports] = useState<GeneratedReport[]>([
    {
      id: "seed-1",
      name: "Grid_Health_Snapshot.csv",
      type: "Grid Health Summary",
      generatedAt: new Date().toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }),
      content: `metric,value\ntotal_meters,${summary.total_meters}\nhealthy,${summary.healthy}\npower_out,${summary.power_out}\ncomm_loss,${summary.comm_loss}\nactive_incidents,${summary.active_incidents}\ntopology_version,${topology.topology_version_id}\n`,
    },
  ]);

  const handleGenerate = () => {
    const stamp = new Date().toISOString().slice(0, 10);
    let name = `GridFault_Report_${stamp}.csv`;
    let content = "";

    if (reportType === "Incident Report") {
      name = `Incident_Report_${stamp}.csv`;
      const header = "incident_id,status,priority,feeder,scope,affected_meters,top_candidate,confidence_pct,assigned_team\n";
      const rows = incidents
        .map((i) =>
          [
            i.id,
            i.status,
            i.priority,
            i.feeder_id,
            i.fault_scope,
            i.affected_meter_count,
            `"${i.candidates[0]?.edge_label ?? i.lca_node_label}"`,
            Math.round(i.top_confidence * 100),
            `"${i.assigned_team_name ?? "Unassigned"}"`,
          ].join(",")
        )
        .join("\n");
      content = header + (rows || "none,NOMINAL,LOW,-,NONE,0,-,100,-");
    } else if (reportType === "Grid Health Summary") {
      name = `Grid_Health_${stamp}.csv`;
      content = `metric,value\ncity,"${topology.city_label}"\ntopology_version,${topology.topology_version_id}\nengine_backend,${summary.engine_backend}\ntotal_meters,${summary.total_meters}\nhealthy,${summary.healthy}\npower_out,${summary.power_out}\ncomm_loss,${summary.comm_loss}\ncritical_out,${summary.critical_out}\n`;
    } else {
      name = `Evaluation_Benchmark_${stamp}.csv`;
      const header = "comm_loss_rate,scenarios,top1_accuracy,top3_accuracy,mrr,false_positives,p95_ms\n";
      const rows = lastEval
        ? lastEval.buckets
            .map((b) => [b.comm_loss_rate, b.total_scenarios, b.top1_accuracy, b.top3_accuracy, b.mrr, b.false_positive_incidents, b.p95_localize_ms].join(","))
            .join("\n")
        : "run_evaluation_first,0,0,0,0,0,0";
      content = header + rows;
    }

    const entry: GeneratedReport = {
      id: `${Date.now()}`,
      name,
      type: reportType,
      generatedAt: new Date().toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }),
      content,
    };
    setReports((prev) => [entry, ...prev]);
    downloadText(name, content);
  };

  return (
    <div className="gf-body">
      <div style={{ fontSize: 17, fontWeight: 700 }}>Reports</div>

      <div className="gf-card" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 12 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ color: "#9fb0c9", fontSize: 12 }}>Report Type:</span>
            <select className="gf-select" value={reportType} onChange={(e) => setReportType(e.target.value as typeof reportType)}>
              <option>Incident Report</option>
              <option>Grid Health Summary</option>
              <option>Benchmark CSV</option>
            </select>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ color: "#9fb0c9", fontSize: 12 }}>Time Range:</span>
            <select className="gf-select" value={timeRange} onChange={(e) => setTimeRange(e.target.value)}>
              <option>Last 24 Hours</option>
              <option>Last 7 Days</option>
              <option>Last 30 Days</option>
            </select>
          </div>
        </div>
        <button className="gf-btn primary" onClick={handleGenerate}>
          <Download size={14} /> Generate Report
        </button>
      </div>

      <div className="gf-grid-2">
        {/* Document Preview Card */}
        <div className="gf-card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div
            style={{
              background: "linear-gradient(180deg,#e2e8f0 0%,#cbd5e1 100%)",
              color: "#0f172a",
              borderRadius: 12,
              padding: 20,
              minHeight: 220,
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
            }}
          >
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <FileText size={20} color="#1d4ed8" />
                <div>
                  <div style={{ fontSize: 16, fontWeight: 700 }}>{reportType}</div>
                  <div style={{ fontSize: 11, color: "#475569" }}>GridFault Analytics · {timeRange}</div>
                </div>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 10, marginTop: 18 }}>
                <div style={{ background: "#f8fafc", borderRadius: 8, padding: 10 }}>
                  <div style={{ fontSize: 10, color: "#64748b" }}>METERS</div>
                  <div className="mono" style={{ fontSize: 17, fontWeight: 700 }}>{summary.total_meters}</div>
                </div>
                <div style={{ background: "#f8fafc", borderRadius: 8, padding: 10 }}>
                  <div style={{ fontSize: 10, color: "#64748b" }}>OUT NOW</div>
                  <div className="mono" style={{ fontSize: 17, fontWeight: 700, color: "#dc2626" }}>{summary.power_out}</div>
                </div>
                <div style={{ background: "#f8fafc", borderRadius: 8, padding: 10 }}>
                  <div style={{ fontSize: 10, color: "#64748b" }}>INCIDENTS</div>
                  <div className="mono" style={{ fontSize: 17, fontWeight: 700, color: "#1d4ed8" }}>{incidents.length}</div>
                </div>
              </div>
            </div>
            <div style={{ fontSize: 10.5, color: "#475569", marginTop: 14 }}>
              Exports live CSV snapshot from your running GridFault instance (read-only synthetic data).
            </div>
          </div>
        </div>

        {/* Recent Reports List */}
        <div className="gf-card">
          <div className="gf-card-head">
            <div className="gf-card-title">Recent Reports</div>
          </div>
          <table className="gf-table">
            <thead>
              <tr>
                <th>Report Name</th>
                <th>Generated On</th>
                <th style={{ textAlign: "right" }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {reports.map((r) => (
                <tr key={r.id}>
                  <td className="mono" style={{ fontSize: 11.5 }}>{r.name}</td>
                  <td style={{ color: "#9fb0c9", fontSize: 11.5 }}>{r.generatedAt}</td>
                  <td style={{ textAlign: "right" }}>
                    <button className="gf-link-btn" onClick={() => downloadText(r.name, r.content)}>
                      Download <Download size={12} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

interface SettingsViewProps {
  topology: TopologySummary;
  summary: MeterStatusSummary;
  weights: { w_topology: number; w_telemetry: number; w_protection: number };
  busy: boolean;
  onChangeWeights: (w: { w_topology: number; w_telemetry: number; w_protection: number }) => void;
  onToggleSwitch: (edge: NetworkEdge) => void;
}

export const SettingsView: React.FC<SettingsViewProps> = ({
  topology,
  summary,
  weights,
  busy,
  onChangeWeights,
  onToggleSwitch,
}) => {
  const [subtab, setSubtab] = useState<"general" | "notifications" | "switches" | "scoring">("general");
  const [emailAlerts, setEmailAlerts] = useState(() => localStorage.getItem("gf_email") !== "0");
  const [smsAlerts, setSmsAlerts] = useState(() => localStorage.getItem("gf_sms") === "1");
  const [inAppAlerts, setInAppAlerts] = useState(() => localStorage.getItem("gf_inapp") !== "0");
  const [savedToast, setSavedToast] = useState(false);

  const switches = topology.edges.filter((e) => e.edge_type === "TIE_SWITCH" || e.edge_type === "BREAKER");

  const savePrefs = () => {
    localStorage.setItem("gf_email", emailAlerts ? "1" : "0");
    localStorage.setItem("gf_sms", smsAlerts ? "1" : "0");
    localStorage.setItem("gf_inapp", inAppAlerts ? "1" : "0");
    setSavedToast(true);
    window.setTimeout(() => setSavedToast(false), 2000);
  };

  return (
    <div className="gf-body">
      <div style={{ fontSize: 17, fontWeight: 700 }}>Settings</div>

      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
        <div className="gf-seg">
          <button className={`gf-seg-btn ${subtab === "general" ? "active" : ""}`} onClick={() => setSubtab("general")}>General</button>
          <button className={`gf-seg-btn ${subtab === "notifications" ? "active" : ""}`} onClick={() => setSubtab("notifications")}>Notifications</button>
          <button className={`gf-seg-btn ${subtab === "switches" ? "active" : ""}`} onClick={() => setSubtab("switches")}>Topology Switches</button>
          <button className={`gf-seg-btn ${subtab === "scoring" ? "active" : ""}`} onClick={() => setSubtab("scoring")}>Scoring Weights</button>
        </div>
        {savedToast && <span className="gf-pill emerald">Saved</span>}
      </div>

      {subtab === "general" && (
        <div className="gf-grid-2">
          <div className="gf-card">
            <div className="gf-card-head"><div className="gf-card-title">System Information</div></div>
            <div style={{ display: "flex", flexDirection: "column", gap: 10, fontSize: 12.8 }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "#9fb0c9" }}>Version</span>
                <span className="mono">v0.1.0</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "#9fb0c9" }}>Grid Region</span>
                <span>Bengaluru East &amp; South-East (Synthetic)</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "#9fb0c9" }}>Graph Engine</span>
                <span className="mono" style={{ color: "#a5b4fc" }}>{summary.engine_backend}</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "#9fb0c9" }}>Topology Version</span>
                <span className="mono" style={{ color: "#60a5fa" }}>v{topology.topology_version_id}</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "#9fb0c9" }}>Operating Mode</span>
                <span className="gf-pill blue">Read-Only Decision Support</span>
              </div>
            </div>
          </div>

          <div className="gf-card">
            <div className="gf-card-head"><div className="gf-card-title">Notifications (Quick Toggles)</div></div>
            {[
              { label: "Email Alerts", value: emailAlerts, set: setEmailAlerts },
              { label: "SMS Alerts", value: smsAlerts, set: setSmsAlerts },
              { label: "In-App Notifications", value: inAppAlerts, set: setInAppAlerts },
            ].map((row) => (
              <div key={row.label} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "9px 0" }}>
                <span>{row.label}</span>
                <button
                  type="button"
                  className={`gf-switch ${row.value ? "on" : ""}`}
                  onClick={() => row.set((v) => !v)}
                  aria-label={row.label}
                />
              </div>
            ))}
            <button className="gf-btn primary" style={{ marginTop: 10 }} onClick={savePrefs}>
              Save Changes
            </button>
          </div>
        </div>
      )}

      {subtab === "notifications" && (
        <div className="gf-card" style={{ maxWidth: 520 }}>
          <div className="gf-card-head"><div className="gf-card-title">Alert Preferences (Local)</div></div>
          <p style={{ color: "#9fb0c9", fontSize: 12, marginTop: 0 }}>
            Stored locally in your browser. External SMS/email webhooks are optional future add-ons.
          </p>
          {[
            { label: "Email Alerts for Critical Loads", value: emailAlerts, set: setEmailAlerts },
            { label: "SMS Alerts for Feeder Trips", value: smsAlerts, set: setSmsAlerts },
            { label: "In-App Live Incident Banners", value: inAppAlerts, set: setInAppAlerts },
          ].map((row) => (
            <div key={row.label} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "10px 0", borderBottom: "1px solid rgba(148,163,184,0.08)" }}>
              <span>{row.label}</span>
              <button type="button" className={`gf-switch ${row.value ? "on" : ""}`} onClick={() => row.set((v) => !v)} />
            </div>
          ))}
          <button className="gf-btn primary" style={{ marginTop: 14 }} onClick={savePrefs}>Save Changes</button>
        </div>
      )}

      {subtab === "switches" && (
        <div className="gf-card">
          <div className="gf-card-head">
            <div>
              <div className="gf-card-title">Topology Switches &amp; RMU Tie Control</div>
              <div style={{ fontSize: 11.5, color: "#9fb0c9", marginTop: 2 }}>
                Toggling updates <span className="mono">topology_version_id</span> and rebuilds Union-Find components + Binary-Lifting LCA tree.
              </div>
            </div>
            <span className="gf-pill blue mono">v{topology.topology_version_id}</span>
          </div>
          <table className="gf-table">
            <thead>
              <tr>
                <th>Edge ID</th>
                <th>Label</th>
                <th>Type</th>
                <th>State</th>
                <th>Active Tree</th>
                <th style={{ textAlign: "right" }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {switches.map((edge) => (
                <tr key={edge.id}>
                  <td className="mono">{edge.id}</td>
                  <td>{edge.label}</td>
                  <td className="mono">{edge.edge_type}</td>
                  <td>
                    <span className={`gf-pill ${edge.switch_state === "CLOSED" ? "emerald" : "amber"}`}>
                      {edge.switch_state}
                    </span>
                  </td>
                  <td className="mono">{edge.is_active_tree_edge ? "YES" : "NO"}</td>
                  <td style={{ textAlign: "right" }}>
                    <button className="gf-btn sm" disabled={busy} onClick={() => onToggleSwitch(edge)}>
                      {edge.switch_state === "CLOSED" ? <ToggleRight size={14} color="#22c55e" /> : <ToggleLeft size={14} color="#f59e0b" />}
                      {edge.switch_state === "CLOSED" ? "Open" : "Close"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {subtab === "scoring" && (
        <div className="gf-card" style={{ maxWidth: 560 }}>
          <div className="gf-card-head"><div className="gf-card-title">Fault Candidate Scoring Weights</div></div>
          <p style={{ color: "#9fb0c9", fontSize: 12, marginTop: 0 }}>
            Used by the Evaluation Lab in Analytics: <span className="mono">w1*F1(R,P) + w2*Telemetry + w3*Protection + tie-break</span>.
          </p>
          <div className="gf-slider-row">
            <span>Topology (F1)</span>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={weights.w_topology}
              onChange={(e) => onChangeWeights({ ...weights, w_topology: Number(e.target.value) })}
            />
            <span className="mono">{weights.w_topology.toFixed(2)}</span>
          </div>
          <div className="gf-slider-row">
            <span>Telemetry</span>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={weights.w_telemetry}
              onChange={(e) => onChangeWeights({ ...weights, w_telemetry: Number(e.target.value) })}
            />
            <span className="mono">{weights.w_telemetry.toFixed(2)}</span>
          </div>
          <div className="gf-slider-row">
            <span>Protection</span>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={weights.w_protection}
              onChange={(e) => onChangeWeights({ ...weights, w_protection: Number(e.target.value) })}
            />
            <span className="mono">{weights.w_protection.toFixed(2)}</span>
          </div>
        </div>
      )}
    </div>
  );
};
