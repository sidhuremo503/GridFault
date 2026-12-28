import { FlaskConical, Play } from "lucide-react";
import React, { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api";
import type { EvalReport, Incident, TopologySummary } from "../types";

interface AnalyticsViewProps {
  topology: TopologySummary;
  incidents: Incident[];
  weights: { w_topology: number; w_telemetry: number; w_protection: number };
  onEvalComplete: (r: EvalReport) => void;
  lastEval: EvalReport | null;
}

const _RANGE_SERIES = {
  "7D": [
    { d: "Day 1", count: 1, health: 99.4 },
    { d: "Day 2", count: 3, health: 98.1 },
    { d: "Day 3", count: 2, health: 98.8 },
    { d: "Day 4", count: 4, health: 97.6 },
    { d: "Day 5", count: 1, health: 99.3 },
    { d: "Day 6", count: 2, health: 98.9 },
    { d: "Today", count: 0, health: 99.6 },
  ],
  "30D": [
    { d: "Apr 1", count: 2, health: 98.2 },
    { d: "Apr 7", count: 4, health: 97.4 },
    { d: "Apr 14", count: 3, health: 98.9 },
    { d: "Apr 21", count: 5, health: 97.8 },
    { d: "Apr 28", count: 2, health: 99.2 },
  ],
  "90D": [
    { d: "Feb", count: 11, health: 98.5 },
    { d: "Mar", count: 14, health: 98.1 },
    { d: "Apr", count: 9, health: 99.1 },
  ],
  "1Y": [
    { d: "Q1", count: 32, health: 98.4 },
    { d: "Q2", count: 41, health: 97.9 },
    { d: "Q3", count: 38, health: 98.2 },
    { d: "Q4", count: 24, health: 99.1 },
  ],
};

const _CAUSES = [
  { name: "Equipment Failure", value: 45, color: "#3b82f6" },
  { name: "Weather / Monsoon", value: 30, color: "#f59e0b" },
  { name: "Overload", value: 15, color: "#22c55e" },
  { name: "Others", value: 10, color: "#64748b" },
];

export const AnalyticsView: React.FC<AnalyticsViewProps> = ({
  topology,
  incidents,
  weights,
  lastEval,
  onEvalComplete,
}) => {
  const [range, setRange] = useState<"7D" | "30D" | "90D" | "1Y">("30D");
  const [scenariosPerNoise, setScenariosPerNoise] = useState(40);
  const [running, setRunning] = useState(false);

  const series = useMemo(() => {
    const base = _RANGE_SERIES[range].map((pt) => ({ ...pt }));
    if (incidents.length > 0 && base.length > 0) {
      base[base.length - 1].count = Math.max(base[base.length - 1].count, incidents.length);
    }
    return base;
  }, [range, incidents.length]);

  const feederPerf = useMemo(
    () =>
      topology.feeders.map((f) => {
        const nodes = topology.nodes.filter((n) => n.feeder_id === f.id && n.node_type === "SECTION_LOAD");
        const total = nodes.reduce((s, n) => s + n.meter_count, 0);
        const out = nodes.reduce((s, n) => s + n.out_count, 0);
        return {
          name: f.id.replace("F-", ""),
          pct: total > 0 ? Math.round(((total - out) / total) * 100) : 100,
        };
      }),
    [topology]
  );

  const runEval = async () => {
    setRunning(true);
    try {
      const report = await api.evaluate({
        scenarios_per_noise: scenariosPerNoise,
        noise_levels: [0.0, 0.1, 0.2],
        false_alarm_rate: 0.02,
        weights,
      });
      onEvalComplete(report);
    } finally {
      setRunning(false);
    }
  };

  const evalChartData =
    lastEval?.buckets.map((b) => ({
      noise: `${Math.round(b.comm_loss_rate * 100)}% Silent`,
      "Top-1 %": Math.round(b.top1_accuracy * 1000) / 10,
      "Top-3 %": Math.round(b.top3_accuracy * 1000) / 10,
      "MRR %": Math.round(b.mrr * 1000) / 10,
    })) ?? [];

  return (
    <div className="gf-body">
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
        <div>
          <div style={{ fontSize: 17, fontWeight: 700 }}>Grid Analytics</div>
          <div style={{ fontSize: 11.5, color: "#647896" }}>
            Synthetic baseline trends paired with live feeder performance &amp; real evaluation benchmarks.
          </div>
        </div>
        <div className="gf-seg">
          {(["7D", "30D", "90D", "1Y"] as const).map((r) => (
            <button key={r} className={`gf-seg-btn ${range === r ? "active" : ""}`} onClick={() => setRange(r)}>
              {r}
            </button>
          ))}
        </div>
      </div>

      {/* 2x2 Mockup Charts */}
      <div className="gf-grid-2">
        <div className="gf-card" style={{ height: 260, display: "flex", flexDirection: "column" }}>
          <div className="gf-card-head">
            <div className="gf-card-title">Outage Trend</div>
            <span className="gf-pill">Synthetic baseline</span>
          </div>
          <div style={{ flex: 1, minHeight: 0 }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={series}>
                <defs>
                  <linearGradient id="outGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.42} />
                    <stop offset="95%" stopColor="#3b82f6" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.1)" />
                <XAxis dataKey="d" stroke="#647896" fontSize={11} />
                <YAxis stroke="#647896" fontSize={11} />
                <Tooltip contentStyle={{ background: "#0b162c", border: "1px solid rgba(148,163,184,0.28)", borderRadius: 8 }} />
                <Area type="monotone" dataKey="count" name="Incidents" stroke="#3b82f6" strokeWidth={2.5} fill="url(#outGrad)" dot={{ r: 3.5 }} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="gf-card" style={{ height: 260, display: "flex", flexDirection: "column" }}>
          <div className="gf-card-head">
            <div className="gf-card-title">Fault Causes</div>
            <span className="gf-pill">Synthetic mix</span>
          </div>
          <div style={{ flex: 1, display: "grid", gridTemplateColumns: "1fr 1fr", alignItems: "center", minHeight: 0 }}>
            <div style={{ height: "100%", position: "relative" }}>
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={_CAUSES} dataKey="value" innerRadius={48} outerRadius={72} paddingAngle={3}>
                    {_CAUSES.map((c) => (
                      <Cell key={c.name} fill={c.color} stroke="none" />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ background: "#0b162c", border: "1px solid rgba(148,163,184,0.28)", borderRadius: 8 }} />
                </PieChart>
              </ResponsiveContainer>
              <div
                className="mono"
                style={{
                  position: "absolute",
                  inset: 0,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: 18,
                  fontWeight: 700,
                  pointerEvents: "none",
                }}
              >
                45%
              </div>
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 9 }}>
              {_CAUSES.map((c) => (
                <div key={c.name} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", fontSize: 12 }}>
                  <span style={{ display: "flex", alignItems: "center", gap: 8, color: "#cbd5e1" }}>
                    <span style={{ width: 9, height: 9, borderRadius: "50%", background: c.color }} />
                    {c.name}
                  </span>
                  <span className="mono" style={{ fontWeight: 600 }}>{c.value}%</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="gf-card">
          <div className="gf-card-head">
            <div className="gf-card-title">Feeder Performance (Live)</div>
          </div>
          {feederPerf.map((f) => (
            <div key={f.name} className="gf-feeder-row">
              <span className="mono" style={{ fontSize: 12, color: "#dbeafe" }}>{f.name}</span>
              <div className="gf-bar-track">
                <div
                  className="gf-bar-fill"
                  style={{
                    width: `${f.pct}%`,
                    background: f.pct >= 96 ? "#22c55e" : f.pct >= 80 ? "#f59e0b" : "#ef4444",
                  }}
                />
              </div>
              <span className="mono" style={{ textAlign: "right", fontSize: 12, fontWeight: 600 }}>{f.pct}%</span>
            </div>
          ))}
        </div>

        <div className="gf-card" style={{ height: 245, display: "flex", flexDirection: "column" }}>
          <div className="gf-card-head">
            <div className="gf-card-title">Grid Health Trend</div>
          </div>
          <div style={{ flex: 1, minHeight: 0 }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={series}>
                <defs>
                  <linearGradient id="hltGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#22c55e" stopOpacity={0.4} />
                    <stop offset="95%" stopColor="#22c55e" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.1)" />
                <XAxis dataKey="d" stroke="#647896" fontSize={11} />
                <YAxis domain={[94, 100]} stroke="#647896" fontSize={11} />
                <Tooltip contentStyle={{ background: "#0b162c", border: "1px solid rgba(148,163,184,0.28)", borderRadius: 8 }} />
                <Area type="monotone" dataKey="health" name="Health %" stroke="#22c55e" strokeWidth={2.5} fill="url(#hltGrad)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Live Localisation Evaluation Lab */}
      <div className="gf-card">
        <div className="gf-card-head" style={{ flexWrap: "wrap" }}>
          <div>
            <div className="gf-card-title">
              <FlaskConical size={16} color="#38bdf8" /> Localisation Accuracy Benchmark (Live Engine)
            </div>
            <div style={{ fontSize: 11.5, color: "#9fb0c9", marginTop: 2 }}>
              Runs real fault trials across 0%, 10%, and 20% COMM_LOSS noise using your weights in Settings.
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <select
              className="gf-select"
              value={scenariosPerNoise}
              onChange={(e) => setScenariosPerNoise(Number(e.target.value))}
            >
              <option value={20}>20 trials / noise</option>
              <option value={40}>40 trials / noise</option>
              <option value={60}>60 trials / noise</option>
            </select>
            <button className="gf-btn primary" disabled={running} onClick={runEval}>
              <Play size={13} /> {running ? "Running..." : "Run Evaluation"}
            </button>
          </div>
        </div>

        {lastEval ? (
          <div className="gf-grid-2" style={{ alignItems: "center" }}>
            <div style={{ height: 220 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={evalChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.1)" />
                  <XAxis dataKey="noise" stroke="#9fb0c9" fontSize={11} />
                  <YAxis domain={[0, 100]} stroke="#9fb0c9" fontSize={11} />
                  <Tooltip contentStyle={{ background: "#0b162c", border: "1px solid rgba(148,163,184,0.28)", borderRadius: 8 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="Top-1 %" fill="#22c55e" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Top-3 %" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="MRR %" fill="#818cf8" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <table className="gf-table mono" style={{ fontSize: 11.5 }}>
              <thead>
                <tr>
                  <th>Silent %</th>
                  <th>Top-1</th>
                  <th>MRR</th>
                  <th>Conf Hit</th>
                  <th>FP</th>
                  <th>p95 ms</th>
                </tr>
              </thead>
              <tbody>
                {lastEval.buckets.map((b) => (
                  <tr key={b.comm_loss_rate}>
                    <td>{Math.round(b.comm_loss_rate * 100)}%</td>
                    <td style={{ color: "#4ade80" }}>{(b.top1_accuracy * 100).toFixed(1)}%</td>
                    <td>{b.mrr.toFixed(3)}</td>
                    <td>{(b.avg_confidence_hit * 100).toFixed(1)}%</td>
                    <td style={{ color: b.false_positive_incidents === 0 ? "#4ade80" : "#f87171" }}>
                      {b.false_positive_incidents}
                    </td>
                    <td>{b.p95_localize_ms.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div style={{ color: "#9fb0c9", padding: "16px 4px", fontSize: 12.2 }}>
            Click <strong>Run Evaluation</strong> to benchmark the live localisation engine right now.
          </div>
        )}
      </div>
    </div>
  );
};
