import {
  Activity,
  ArrowRight,
  Bell,
  CheckCircle2,
  Cpu,
  Gauge,
  MapPin,
  Network,
  Zap,
} from "lucide-react";
import React, { useMemo } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type {
  Incident,
  MeterStatusSummary,
  SimulationResult,
  TelemetryEventRecord,
  TopologySummary,
} from "../types";
import { GridMap, type MapBasemap } from "./GridMap";
import { HealthGauge, type NavPage } from "./ShellComponents";

interface DashboardViewProps {
  topology: TopologySummary;
  summary: MeterStatusSummary;
  incidents: Incident[];
  recentEvents: TelemetryEventRecord[];
  selectedIncident: Incident | null;
  basemap: MapBasemap;
  lastSim: SimulationResult | null;
  onChangeBasemap: (bm: MapBasemap) => void;
  onNavigate: (p: NavPage) => void;
  onInspectIncident: (id: string) => void;
  onDismissToast: () => void;
}

const _POWER_TREND = [
  { t: "12AM", actual: 520, forecast: 510 },
  { t: "2AM", actual: 485, forecast: 495 },
  { t: "4AM", actual: 495, forecast: 505 },
  { t: "6AM", actual: 615, forecast: 600 },
  { t: "8AM", actual: 830, forecast: 810 },
  { t: "10AM", actual: 940, forecast: 930 },
  { t: "12PM", actual: 1090, forecast: 1070 },
  { t: "2PM", actual: 1210, forecast: 1180 },
  { t: "4PM", actual: 1265, forecast: 1220 },
  { t: "6PM", actual: 1140, forecast: 1160 },
  { t: "8PM", actual: 970, forecast: 990 },
  { t: "10PM", actual: 790, forecast: 810 },
  { t: "12AM", actual: 730, forecast: 740 },
];

export const DashboardView: React.FC<DashboardViewProps> = ({
  topology,
  summary,
  incidents,
  recentEvents,
  selectedIncident,
  basemap,
  lastSim,
  onChangeBasemap,
  onNavigate,
  onInspectIncident,
  onDismissToast,
}) => {
  const activeIncidents = useMemo(() => incidents.filter((i) => i.status !== "RESOLVED"), [incidents]);
  const transformerCount = useMemo(
    () => topology.nodes.filter((n) => n.node_type === "TRANSFORMER").length,
    [topology.nodes]
  );

  const healthPct = useMemo(() => {
    if (summary.total_meters === 0) return 100;
    return ((summary.total_meters - summary.power_out) / summary.total_meters) * 100;
  }, [summary]);

  // Compute live Feeder Health % bars from node meter counts
  const feederHealth = useMemo(() => {
    return topology.feeders.map((f) => {
      const fNodes = topology.nodes.filter((n) => n.feeder_id === f.id && n.node_type === "SECTION_LOAD");
      const total = fNodes.reduce((s, n) => s + n.meter_count, 0);
      const out = fNodes.reduce((s, n) => s + n.out_count, 0);
      const pct = total > 0 ? Math.round(((total - out) / total) * 100) : 100;
      return { id: f.id, name: f.name.split("–")[0].split(" ")[0] + " " + f.id.slice(-1), fullName: f.name, pct, out };
    });
  }, [topology]);

  // Top affected areas sorted live by outage meters
  const topAffectedAreas = useMemo(() => {
    const outNodes = topology.nodes
      .filter((n) => n.node_type === "SECTION_LOAD" && n.out_count > 0)
      .sort((a, b) => b.out_count - a.out_count)
      .slice(0, 4);
    if (outNodes.length > 0) {
      return outNodes.map((n) => ({ area: n.area_name, meters: n.out_count, live: true }));
    }
    return [
      { area: "Indiranagar 100ft", meters: 0, live: false },
      { area: "Koramangala 4th–6th", meters: 0, live: false },
      { area: "HSR Sector 1–2", meters: 0, live: false },
    ];
  }, [topology.nodes]);

  // Human-readable recent activity feed
  const activityFeed = useMemo(() => {
    const items: { time: string; color: string; title: string; desc: string }[] = [];
    for (const inc of activeIncidents.slice(0, 3)) {
      items.push({
        time: new Date(inc.updated_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false }),
        color: "#ef4444",
        title: `Possible fault on ${inc.feeder_name}`,
        desc: `${inc.affected_meter_count} meters · ${Math.round(inc.top_confidence * 100)}% confidence`,
      });
    }
    for (const ev of recentEvents.slice(0, Math.max(0, 4 - items.length))) {
      const isBad = ev.event_type === "LAST_GASP" || ev.event_type === "PROTECTION_TRIP" || ev.event_type === "POWER_OUT";
      const isWarn = ev.event_type === "COMM_LOSS" || ev.event_type === "VOLTAGE_SAG";
      items.push({
        time: new Date(ev.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false }),
        color: isBad ? "#f59e0b" : isWarn ? "#38bdf8" : "#22c55e",
        title: ev.event_type.replace(/_/g, " ").toLowerCase().replace(/^./, (c) => c.toUpperCase()),
        desc: `${ev.meter_id ?? ev.edge_id ?? ev.node_id ?? "Grid node"} · ${ev.source}`,
      });
    }
    if (items.length === 0) {
      items.push(
        { time: "Live", color: "#22c55e", title: "Normal operation", desc: "All feeders and DTRs operating cleanly." },
        { time: "Live", color: "#3b82f6", title: `Monitoring ${summary.total_meters.toLocaleString()} meters`, desc: `${topology.feeders.length} feeders · ${transformerCount} DTRs online.` },
        { time: "Info", color: "#22c55e", title: "Ready for simulation", desc: "Use Simulate Fault in top bar to inject an outage." }
      );
    }
    return items.slice(0, 4);
  }, [activeIncidents, recentEvents, summary.total_meters, topology.feeders.length, transformerCount]);

  return (
    <div className="gf-body">
      {lastSim && (
        <div className="gf-toast">
          <div>
            <strong className="mono">{lastSim.scenario}</strong> — {lastSim.note}{" "}
            <span className="mono" style={{ color: "#7dd3fc" }}>({lastSim.ingest_result.processing_ms} ms)</span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            {lastSim.hit_top1 === true && <span className="gf-pill emerald">TOP-1 HIT</span>}
            {lastSim.hit_top1 === false && lastSim.hit_top3 === true && <span className="gf-pill amber">TOP-3 HIT</span>}
            {lastSim.scenario === "COMMS_LOSS_STORM" && lastSim.ingest_result.active_incidents === 0 && (
              <span className="gf-pill emerald">0 FALSE ALARMS</span>
            )}
            <button className="gf-btn sm" onClick={onDismissToast}>Dismiss</button>
          </div>
        </div>
      )}

      {/* Top 4 KPI Cards */}
      <div className="gf-kpi-row">
        <div className="gf-kpi-card">
          <div className="gf-kpi-icon blue">
            <Network size={22} />
          </div>
          <div>
            <div className="gf-kpi-label">Total Feeders</div>
            <div className="gf-kpi-value mono">{topology.feeders.length}</div>
          </div>
        </div>

        <div className="gf-kpi-card">
          <div className="gf-kpi-icon emerald">
            <Cpu size={22} />
          </div>
          <div>
            <div className="gf-kpi-label">Transformers</div>
            <div className="gf-kpi-value mono">{transformerCount}</div>
          </div>
        </div>

        <div className="gf-kpi-card">
          <div className="gf-kpi-icon violet">
            <Gauge size={22} />
          </div>
          <div>
            <div className="gf-kpi-label">Smart Meters</div>
            <div className="gf-kpi-value mono">
              {summary.total_meters.toLocaleString()}
              {summary.comm_loss > 0 && (
                <span className="gf-kpi-delta" style={{ color: "#fbbf24" }}>
                  {summary.comm_loss} silent
                </span>
              )}
            </div>
          </div>
        </div>

        <div className={`gf-kpi-card ${healthPct >= 95 ? "health-tint" : "warn-tint"}`}>
          <div className={`gf-kpi-icon ${healthPct >= 95 ? "emerald" : "rose"}`}>
            <CheckCircle2 size={22} />
          </div>
          <div>
            <div className="gf-kpi-label">Grid Health</div>
            <div className="gf-kpi-value mono">
              {healthPct.toFixed(1)}%
              <span className="gf-kpi-delta" style={{ color: summary.power_out > 0 ? "#f87171" : "#4ade80" }}>
                {summary.power_out > 0 ? `${summary.power_out} out` : "Nominal"}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Mid Row: Map Overview + Activity / Health Gauge */}
      <div className="gf-dash-mid">
        <div className="gf-card" style={{ display: "flex", flexDirection: "column", padding: "14px 16px" }}>
          <div className="gf-card-head" style={{ marginBottom: 10 }}>
            <div className="gf-card-title">
              <MapPin size={16} color="#60a5fa" /> Grid Network Overview
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span className="gf-pill blue">Bengaluru</span>
              <button className="gf-link-btn" onClick={() => onNavigate("map")}>
                Expand <ArrowRight size={13} />
              </button>
            </div>
          </div>
          <div style={{ flex: 1, height: 340, minHeight: 320 }}>
            <GridMap
              topology={topology}
              selectedIncident={selectedIncident}
              highlightedEdgeId={selectedIncident?.candidates[0]?.edge_id ?? null}
              basemap={basemap}
              compact
              onChangeBasemap={onChangeBasemap}
              onSelectEdge={() => onNavigate("map")}
            />
          </div>
        </div>

        <div className="gf-dash-right">
          <div className="gf-card" style={{ flex: 1 }}>
            <div className="gf-card-head">
              <div className="gf-card-title">
                <Bell size={15} color="#93c5fd" /> Recent Activity
              </div>
              <button className="gf-link-btn" onClick={() => onNavigate("incidents")}>
                View All <ArrowRight size={13} />
              </button>
            </div>
            <div className="gf-activity-list">
              {activityFeed.map((item, idx) => (
                <div key={idx} className="gf-activity-row">
                  <span className="gf-activity-dot" style={{ background: item.color }} />
                  <span className="gf-activity-time">{item.time}</span>
                  <div>
                    <div className="gf-activity-title">{item.title}</div>
                    <div className="gf-activity-desc">{item.desc}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="gf-card">
            <div className="gf-card-head" style={{ marginBottom: 6 }}>
              <div className="gf-card-title">
                <Activity size={15} color="#4ade80" /> Grid Health
              </div>
              <span className={`gf-pill ${healthPct >= 95 ? "emerald" : healthPct >= 85 ? "amber" : "rose"}`}>
                {healthPct >= 95 ? "Healthy" : healthPct >= 85 ? "Degraded" : "Alert"}
              </span>
            </div>
            <HealthGauge percent={healthPct} />
          </div>
        </div>
      </div>

      {/* Bottom 3-Card Row */}
      <div className="gf-dash-bot">
        <div className="gf-card" style={{ minHeight: 215, display: "flex", flexDirection: "column" }}>
          <div className="gf-card-head">
            <div className="gf-card-title">
              <Zap size={15} color="#60a5fa" /> Power Flow Trend
            </div>
            <span className="gf-pill">Synthetic 24h</span>
          </div>
          <div style={{ flex: 1, minHeight: 150 }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={_POWER_TREND} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                <defs>
                  <linearGradient id="pfGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#3b82f6" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.1)" />
                <XAxis dataKey="t" stroke="#647896" fontSize={10} interval={2} />
                <YAxis stroke="#647896" fontSize={10} />
                <Tooltip
                  contentStyle={{
                    background: "#0b162c",
                    border: "1px solid rgba(148,163,184,0.28)",
                    borderRadius: 8,
                    color: "#f1f5f9",
                    fontSize: 11.5,
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="actual"
                  name="Actual (kW eq)"
                  stroke="#3b82f6"
                  strokeWidth={2.2}
                  fill="url(#pfGrad)"
                  dot={{ r: 2.5, fill: "#60a5fa" }}
                />
                <Line
                  type="monotone"
                  dataKey="forecast"
                  name="Forecast"
                  stroke="#64748b"
                  strokeDasharray="4 4"
                  strokeWidth={1.5}
                  dot={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="gf-card">
          <div className="gf-card-head">
            <div className="gf-card-title">Feeder Status</div>
            <span className="gf-pill">{feederHealth.length} Feeders</span>
          </div>
          {feederHealth.map((f) => {
            const barBg =
              f.pct >= 96
                ? "linear-gradient(90deg,#16a34a,#22c55e)"
                : f.pct >= 80
                ? "linear-gradient(90deg,#d97706,#f59e0b)"
                : "linear-gradient(90deg,#dc2626,#ef4444)";
            return (
              <div key={f.id} className="gf-feeder-row" title={f.fullName}>
                <span style={{ fontSize: 12, color: "#dbeafe", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {f.name}
                </span>
                <div className="gf-bar-track">
                  <div className="gf-bar-fill" style={{ width: `${f.pct}%`, background: barBg }} />
                </div>
                <span className="mono" style={{ textAlign: "right", fontSize: 12, fontWeight: 600 }}>
                  {f.pct}%
                </span>
              </div>
            );
          })}
        </div>

        <div className="gf-card">
          <div className="gf-card-head">
            <div className="gf-card-title">
              <MapPin size={14} color="#60a5fa" /> Top Affected Areas
            </div>
            <button
              className="gf-link-btn"
              onClick={() => {
                if (activeIncidents[0]) onInspectIncident(activeIncidents[0].id);
                else onNavigate("incidents");
              }}
            >
              View Details <ArrowRight size={13} />
            </button>
          </div>
          <table className="gf-table">
            <thead>
              <tr>
                <th>Area</th>
                <th style={{ textAlign: "right" }}>Meters Impacted</th>
              </tr>
            </thead>
            <tbody>
              {topAffectedAreas.map((row) => (
                <tr key={row.area}>
                  <td>{row.area}</td>
                  <td
                    className="mono"
                    style={{ textAlign: "right", fontWeight: 600, color: row.meters > 0 ? "#fca5a5" : "#4ade80" }}
                  >
                    {row.meters > 0 ? `${row.meters}` : "0 (OK)"}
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
