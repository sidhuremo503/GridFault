import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api";
import { AnalyticsView } from "./components/AnalyticsView";
import { DashboardView } from "./components/DashboardView";
import { GridMap, type MapBasemap, type MapLayerVisibility } from "./components/GridMap";
import { IncidentsView } from "./components/IncidentsView";
import { ReportsView, SettingsView } from "./components/ReportsAndSettings";
import { Sidebar, Topbar, type NavPage } from "./components/ShellComponents";
import type {
  EvalReport,
  Incident,
  MeterStatusSummary,
  NetworkEdge,
  SimulationResult,
  TelemetryEventRecord,
  TopologySummary,
} from "./types";

export default function App() {
  const [page, setPage] = useState<NavPage>("dashboard");
  const [topology, setTopology] = useState<TopologySummary | null>(null);
  const [summary, setSummary] = useState<MeterStatusSummary | null>(null);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [recentEvents, setRecentEvents] = useState<TelemetryEventRecord[]>([]);
  const [selectedIncidentId, setSelectedIncidentId] = useState<string | null>(null);
  const [highlightedEdgeId, setHighlightedEdgeId] = useState<string | null>(null);
  const [basemap, setBasemap] = useState<MapBasemap>("dark");
  const [layerVis, setLayerVis] = useState<MapLayerVisibility>({
    substations: true,
    transformers: true,
    meters: true,
    feeders: true,
    faults: true,
    crews: true,
  });
  const [weights, setWeights] = useState({ w_topology: 0.6, w_telemetry: 0.2, w_protection: 0.2 });
  const [lastEval, setLastEval] = useState<EvalReport | null>(null);
  const [lastSim, setLastSim] = useState<SimulationResult | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  const refreshAll = useCallback(async () => {
    try {
      const [topo, sum, incs, evs] = await Promise.all([
        api.getTopology(),
        api.getSummary(),
        api.getIncidents("ALL"),
        api.getRecentEvents(80),
      ]);
      setTopology(topo);
      setSummary(sum);
      setIncidents(incs);
      setRecentEvents(evs);
      setErrorMsg(null);
      setSelectedIncidentId((prev) => {
        if (prev && incs.some((i) => i.id === prev)) return prev;
        return incs.find((i) => i.status !== "RESOLVED")?.id ?? incs[0]?.id ?? null;
      });
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : "Failed to connect to GridFault API");
    }
  }, []);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  useEffect(() => {
    let closed = false;
    let timer: number | undefined;
    const connect = () => {
      if (closed) return;
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${window.location.host}/ws`);
      wsRef.current = ws;
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => {
        setWsConnected(false);
        if (!closed) timer = window.setTimeout(connect, 2500);
      };
      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === "state_update") {
            setSummary(msg.data.summary);
            setIncidents(msg.data.incidents);
          } else if (msg.type === "topology_update") {
            setTopology(msg.data);
          }
        } catch {
          // keepalive ignored
        }
      };
    };
    connect();
    return () => {
      closed = true;
      if (timer) window.clearTimeout(timer);
      wsRef.current?.close();
    };
  }, []);

  const activeIncidents = useMemo(() => incidents.filter((i) => i.status !== "RESOLVED"), [incidents]);
  const selectedIncident = useMemo(
    () => incidents.find((i) => i.id === selectedIncidentId) ?? activeIncidents[0] ?? null,
    [incidents, activeIncidents, selectedIncidentId]
  );

  const handleSimulate = async (scenario: string, extra?: Record<string, unknown>) => {
    setBusy(true);
    try {
      const res = await api.simulate({ scenario, ...extra });
      setLastSim(res);
      await refreshAll();
      if (res.incidents.length > 0) {
        setSelectedIncidentId(res.incidents[0].id);
        setHighlightedEdgeId(res.incidents[0].candidates[0]?.edge_id ?? null);
      }
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async () => {
    setBusy(true);
    try {
      await api.resetGrid();
      setLastSim(null);
      setHighlightedEdgeId(null);
      setSelectedIncidentId(null);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const handleAssignTeam = async (incidentId: string, teamId?: string) => {
    setBusy(true);
    try {
      const updated = await api.assignTeam(incidentId, teamId);
      setIncidents((prev) => prev.map((i) => (i.id === updated.id ? updated : i)));
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const handleUpdateStatus = async (incidentId: string, status: "ACKNOWLEDGED" | "IN_PROGRESS" | "RESOLVED") => {
    setBusy(true);
    try {
      const updated = await api.updateIncidentStatus(incidentId, status);
      setIncidents((prev) => prev.map((i) => (i.id === updated.id ? updated : i)));
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const handleToggleSwitch = async (edge: NetworkEdge) => {
    setBusy(true);
    try {
      const next = edge.switch_state === "OPEN" ? "CLOSED" : "OPEN";
      const updated = await api.toggleSwitch(edge.id, next);
      setTopology(updated);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const toggleLayer = (key: keyof MapLayerVisibility) => {
    setLayerVis((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <div className="gf-shell">
      <Sidebar
        page={page}
        activeIncidentCount={activeIncidents.length}
        engineBackend={summary?.engine_backend ?? "loading"}
        topologyVersion={topology?.topology_version_id ?? 1}
        onNavigate={setPage}
      />

      <div className="gf-main">
        <Topbar wsConnected={wsConnected} busy={busy} onSimulate={handleSimulate} onReset={handleReset} />

        {errorMsg && (
          <div style={{ padding: "8px 20px", background: "rgba(239,68,68,0.18)", borderBottom: "1px solid rgba(239,68,68,0.4)", color: "#fecaca", fontSize: 12 }}>
            {errorMsg}
          </div>
        )}

        {!topology || !summary ? (
          <div className="gf-body" style={{ alignItems: "center", justifyContent: "center", color: "#9fb0c9" }}>
            Loading GridFault Bengaluru distribution grid...
          </div>
        ) : page === "dashboard" ? (
          <DashboardView
            topology={topology}
            summary={summary}
            incidents={incidents}
            recentEvents={recentEvents}
            selectedIncident={selectedIncident}
            basemap={basemap}
            lastSim={lastSim}
            onChangeBasemap={setBasemap}
            onNavigate={setPage}
            onInspectIncident={(id) => {
              setSelectedIncidentId(id);
              setPage("incidents");
            }}
            onDismissToast={() => setLastSim(null)}
          />
        ) : page === "map" ? (
          <div className="gf-body map-fill">
            <div className="gf-map-page">
              <GridMap
                topology={topology}
                selectedIncident={selectedIncident}
                highlightedEdgeId={highlightedEdgeId}
                basemap={basemap}
                visibility={layerVis}
                onChangeBasemap={setBasemap}
                onSelectEdge={(edge) => setHighlightedEdgeId(edge.id)}
              />
              <div className="gf-card" style={{ display: "flex", flexDirection: "column", gap: 14, overflowY: "auto" }}>
                <div>
                  <div className="gf-card-title" style={{ marginBottom: 8 }}>Map Controls</div>
                  {(
                    [
                      ["substations", "Substations"],
                      ["transformers", "Transformers"],
                      ["meters", "Meter Sections"],
                      ["feeders", "Feeders & Ties"],
                      ["faults", "Faults & Crew Route"],
                      ["crews", "Crew Depots"],
                    ] as [keyof MapLayerVisibility, string][]
                  ).map(([k, lbl]) => (
                    <label key={k} className="gf-check-row">
                      <input type="checkbox" checked={layerVis[k]} onChange={() => toggleLayer(k)} />
                      {lbl}
                    </label>
                  ))}
                </div>

                <div style={{ borderTop: "1px solid rgba(148,163,184,0.12)", paddingTop: 12 }}>
                  <div style={{ fontSize: 12, color: "#9fb0c9", marginBottom: 6 }}>View Layers</div>
                  <select className="gf-select" style={{ width: "100%" }} value={basemap} onChange={(e) => setBasemap(e.target.value as MapBasemap)}>
                    <option value="dark">Dark Canvas (No Key)</option>
                    <option value="satellite">Satellite Imagery</option>
                    <option value="street">Street Map (OSM)</option>
                    <option value="schematic">Schematic Grid</option>
                  </select>
                </div>

                {selectedIncident && (
                  <div style={{ borderTop: "1px solid rgba(148,163,184,0.12)", paddingTop: 12 }}>
                    <div style={{ fontSize: 12, color: "#9fb0c9", marginBottom: 6 }}>Active Fault Focus</div>
                    <div style={{ fontWeight: 700 }} className="mono">{selectedIncident.id}</div>
                    <div style={{ fontSize: 11.5, color: "#cbd5e1", marginTop: 3 }}>
                      {selectedIncident.candidates[0]?.edge_label}
                    </div>
                    <div className="mono" style={{ fontSize: 11, color: "#fca5a5", marginTop: 4 }}>
                      {Math.round(selectedIncident.top_confidence * 100)}% · {selectedIncident.affected_meter_count} meters
                    </div>
                    <button
                      className="gf-btn primary sm"
                      style={{ width: "100%", marginTop: 10 }}
                      onClick={() => setPage("incidents")}
                    >
                      Inspect Candidate Details
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>
        ) : page === "incidents" ? (
          <IncidentsView
            incidents={incidents}
            recentEvents={recentEvents}
            selectedIncident={selectedIncident}
            busy={busy}
            onSelectIncident={(id) => {
              setSelectedIncidentId(id);
              const found = incidents.find((i) => i.id === id);
              if (found) setHighlightedEdgeId(found.candidates[0]?.edge_id ?? null);
            }}
            onAssignTeam={handleAssignTeam}
            onUpdateStatus={handleUpdateStatus}
            onShowOnMap={(id) => {
              setSelectedIncidentId(id);
              const found = incidents.find((i) => i.id === id);
              if (found) setHighlightedEdgeId(found.candidates[0]?.edge_id ?? null);
              setPage("map");
            }}
          />
        ) : page === "analytics" ? (
          <AnalyticsView
            topology={topology}
            incidents={incidents}
            weights={weights}
            lastEval={lastEval}
            onEvalComplete={setLastEval}
          />
        ) : page === "reports" ? (
          <ReportsView incidents={incidents} summary={summary} topology={topology} lastEval={lastEval} />
        ) : (
          <SettingsView
            topology={topology}
            summary={summary}
            weights={weights}
            busy={busy}
            onChangeWeights={setWeights}
            onToggleSwitch={handleToggleSwitch}
          />
        )}
      </div>
    </div>
  );
}
