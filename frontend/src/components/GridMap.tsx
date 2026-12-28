import L from "leaflet";
import { LocateFixed } from "lucide-react";
import React, { useEffect, useMemo, useRef } from "react";
import type { Incident, NetworkEdge, NetworkNode, TopologySummary } from "../types";

export type MapBasemap = "dark" | "satellite" | "street" | "schematic";

export interface MapLayerVisibility {
  substations: boolean;
  transformers: boolean;
  meters: boolean;
  feeders: boolean;
  faults: boolean;
  crews: boolean;
}

interface GridMapProps {
  topology: TopologySummary;
  selectedIncident: Incident | null;
  highlightedEdgeId: string | null;
  basemap: MapBasemap;
  visibility?: MapLayerVisibility;
  compact?: boolean;
  onSelectEdge?: (edge: NetworkEdge) => void;
  onChangeBasemap?: (bm: MapBasemap) => void;
}

const DEFAULT_VIS: MapLayerVisibility = {
  substations: true,
  transformers: true,
  meters: true,
  feeders: true,
  faults: true,
  crews: true,
};

export const GridMap: React.FC<GridMapProps> = ({
  topology,
  selectedIncident,
  highlightedEdgeId,
  basemap,
  visibility = DEFAULT_VIS,
  compact = false,
  onSelectEdge,
  onChangeBasemap,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileGroupRef = useRef<L.LayerGroup | null>(null);
  const overlayRef = useRef<L.LayerGroup | null>(null);

  const nodeMap = useMemo(() => {
    const m: Record<string, NetworkNode> = {};
    topology.nodes.forEach((n) => {
      m[n.id] = n;
    });
    return m;
  }, [topology.nodes]);

  const candidateRankMap = useMemo(() => {
    const m: Record<string, number> = {};
    selectedIncident?.candidates.forEach((c) => {
      m[c.edge_id] = c.rank;
    });
    return m;
  }, [selectedIncident]);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center: [12.950, 77.640],
      zoom: compact ? 12 : 13,
      zoomControl: false,
      attributionControl: true,
    });
    L.control.zoom({ position: "bottomleft" }).addTo(map);
    tileGroupRef.current = L.layerGroup().addTo(map);
    overlayRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    const resizeObs = new ResizeObserver(() => map.invalidateSize());
    resizeObs.observe(containerRef.current);

    return () => {
      resizeObs.disconnect();
      map.remove();
      mapRef.current = null;
      tileGroupRef.current = null;
      overlayRef.current = null;
    };
  }, [compact]);

  useEffect(() => {
    const tg = tileGroupRef.current;
    if (!tg) return;
    tg.clearLayers();

    if (basemap === "dark") {
      L.tileLayer(
        "https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        { attribution: "Tiles &copy; Esri", maxZoom: 16 }
      ).addTo(tg);
      L.tileLayer(
        "https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
        { maxZoom: 16, opacity: 0.78 }
      ).addTo(tg);
    } else if (basemap === "satellite") {
      L.tileLayer(
        "https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        { attribution: "Imagery &copy; Esri", maxZoom: 17 }
      ).addTo(tg);
      L.tileLayer(
        "https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
        { maxZoom: 16, opacity: 0.7 }
      ).addTo(tg);
    } else if (basemap === "street") {
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap",
        maxZoom: 19,
        opacity: 0.72,
      }).addTo(tg);
    } else {
      for (let lat = 12.90; lat <= 13.00; lat += 0.01) {
        L.polyline(
          [
            [lat, 77.60],
            [lat, 77.68],
          ],
          { color: "rgba(96,165,250,0.09)", weight: 1, interactive: false }
        ).addTo(tg);
      }
      for (let lng = 77.60; lng <= 77.68; lng += 0.01) {
        L.polyline(
          [
            [12.90, lng],
            [13.00, lng],
          ],
          { color: "rgba(96,165,250,0.09)", weight: 1, interactive: false }
        ).addTo(tg);
      }
    }
  }, [basemap]);

  useEffect(() => {
    const lg = overlayRef.current;
    if (!lg) return;
    lg.clearLayers();

    if (visibility.feeders) {
      for (const edge of topology.edges) {
        const src = nodeMap[edge.source_node];
        const tgt = nodeMap[edge.target_node];
        if (!src || !tgt) continue;

        const rank = candidateRankMap[edge.id];
        const isTop = visibility.faults && rank === 1;
        const isAlt = visibility.faults && rank !== undefined && rank > 1;
        const isSelected = highlightedEdgeId === edge.id;

        let color = edge.edge_type === "FEEDER_LINE" || edge.edge_type === "BREAKER" ? "#f59e0b" : "#38bdf8";
        let weight = edge.edge_type === "FEEDER_LINE" || edge.edge_type === "BREAKER" ? 3.2 : 2.1;
        let dashArray: string | undefined;
        let opacity = 0.85;
        let className = "";

        if (edge.edge_type === "TIE_SWITCH") {
          color = edge.switch_state === "CLOSED" ? "#22c55e" : "#64748b";
          dashArray = edge.switch_state === "OPEN" ? "5,6" : undefined;
          weight = edge.switch_state === "CLOSED" ? 2.8 : 1.6;
          opacity = edge.switch_state === "CLOSED" ? 0.95 : 0.6;
        } else if (edge.switch_state === "OPEN") {
          color = "#475569";
          dashArray = "4,5";
          opacity = 0.55;
        }

        if (isTop || isSelected) {
          color = "#ef4444";
          weight = 5.5;
          opacity = 1;
          className = "gf-pulse-edge";
        } else if (isAlt) {
          color = "#fb923c";
          weight = 4;
          opacity = 0.95;
        } else if (visibility.faults && edge.protection_alarm) {
          color = "#ef4444";
          weight = 4.2;
        }

        const line = L.polyline(
          [
            [src.lat, src.lng],
            [tgt.lat, tgt.lng],
          ],
          { color, weight, opacity, dashArray, className }
        );
        line.bindTooltip(
          `<strong>${edge.label}</strong><br/>${edge.edge_type} · ${edge.switch_state} · ${Math.round(edge.length_m)}m${
            rank ? `<br/><span style="color:#fca5a5">Candidate #${rank}</span>` : ""
          }`,
          { sticky: true }
        );
        if (onSelectEdge) {
          line.on("click", () => onSelectEdge(edge));
        }
        line.addTo(lg);
      }
    }

    const route = selectedIncident?.dispatch_route ?? selectedIncident?.recommended_routes?.[0];
    if (visibility.faults && route && route.route_coords.length >= 2) {
      L.polyline(route.route_coords, {
        color: "#38bdf8",
        weight: 3.5,
        dashArray: selectedIncident?.dispatch_route ? undefined : "7,6",
        opacity: 0.92,
      })
        .bindTooltip(
          `<strong>Crew Route (Dijkstra)</strong><br/>${route.team_name} · ${route.distance_km} km · ETA ${route.eta_minutes} min`,
          { sticky: true }
        )
        .addTo(lg);
    }

    for (const node of topology.nodes) {
      if (node.node_type === "SUBSTATION" && visibility.substations) {
        const icon = L.divIcon({
          className: "",
          html: `<div style="width:20px;height:20px;border-radius:50%;background:#10b981;border:3px solid #d1fae5;box-shadow:0 0 16px rgba(16,185,129,0.75);"></div>`,
          iconSize: [20, 20],
          iconAnchor: [10, 10],
        });
        L.marker([node.lat, node.lng], { icon })
          .bindTooltip(`<strong>${node.label}</strong><br/>66/11 kV Substation`)
          .addTo(lg);
      } else if (node.node_type === "TRANSFORMER" && visibility.transformers) {
        const icon = L.divIcon({
          className: "",
          html: `<div style="width:12px;height:12px;border-radius:3px;background:#3b82f6;border:1.5px solid #dbeafe;box-shadow:0 0 10px rgba(59,130,246,0.55);"></div>`,
          iconSize: [12, 12],
          iconAnchor: [6, 6],
        });
        L.marker([node.lat, node.lng], { icon })
          .bindTooltip(`<strong>${node.label}</strong><br/>${node.area_name}`)
          .addTo(lg);
      } else if (node.node_type === "SECTION_LOAD" && visibility.meters) {
        const outRatio = node.meter_count > 0 ? node.out_count / node.meter_count : 0;
        const clRatio = node.meter_count > 0 ? node.comm_loss_count / node.meter_count : 0;
        const fill = outRatio >= 0.15 ? "#ef4444" : clRatio >= 0.15 ? "#f59e0b" : "#cbd5e1";
        L.circleMarker([node.lat, node.lng], {
          radius: outRatio >= 0.15 ? 5.5 : 3.6,
          fillColor: fill,
          color: outRatio >= 0.15 ? "#fee2e2" : "#0f172a",
          weight: outRatio >= 0.15 ? 1.8 : 1,
          fillOpacity: 0.95,
        })
          .bindTooltip(
            `<strong>${node.label}</strong><br/><span style="color:#4ade80">${node.healthy_count} OK</span> · <span style="color:#f87171">${node.out_count} OUT</span> · <span style="color:#fbbf24">${node.comm_loss_count} SILENT</span>`
          )
          .addTo(lg);
      }
    }

    if (visibility.crews) {
      for (const team of topology.teams) {
        const icon = L.divIcon({
          className: "",
          html: `<div style="width:18px;height:18px;border-radius:5px;background:#0f172a;border:1.8px solid ${
            team.availability === "AVAILABLE" ? "#38bdf8" : "#fbbf24"
          };color:#e0f2fe;font-size:9px;font-weight:700;display:flex;align-items:center;justify-content:center;box-shadow:0 2px 8px rgba(0,0,0,0.6);">T</div>`,
          iconSize: [18, 18],
          iconAnchor: [9, 9],
        });
        L.marker([team.lat, team.lng], { icon })
          .bindTooltip(`<strong>${team.team_name}</strong><br/>${team.availability}`)
          .addTo(lg);
      }
    }

    if (visibility.faults && selectedIncident) {
      const topCand = selectedIncident.candidates[0];
      const src = topCand ? nodeMap[topCand.source_node] : undefined;
      const tgt = topCand ? nodeMap[topCand.target_node] : undefined;
      const lat = src && tgt ? (src.lat + tgt.lat) / 2 : nodeMap[selectedIncident.lca_node_id]?.lat;
      const lng = src && tgt ? (src.lng + tgt.lng) / 2 : nodeMap[selectedIncident.lca_node_id]?.lng;

      if (lat !== undefined && lng !== undefined) {
        const triIcon = L.divIcon({
          className: "",
          html: `
            <div class="gf-fault-ping" style="width:32px;height:32px;">
              <svg width="28" height="28" viewBox="0 0 28 28" style="position:relative;z-index:2;filter:drop-shadow(0 0 10px rgba(239,68,68,0.95));">
                <path d="M14 2 L26 24 L2 24 Z" fill="#dc2626" stroke="#fecaca" stroke-width="2" stroke-linejoin="round"/>
                <rect x="13" y="10" width="2" height="7" rx="1" fill="#fff"/>
                <circle cx="14" cy="20.5" r="1.4" fill="#fff"/>
              </svg>
            </div>
          `,
          iconSize: [32, 32],
          iconAnchor: [16, 16],
        });
        L.marker([lat, lng], { icon: triIcon, zIndexOffset: 900 }).addTo(lg);

        const calloutIcon = L.divIcon({
          className: "",
          html: `
            <div class="gf-fault-callout">
              <div style="font-weight:700;color:#fff;">Possible Fault Location</div>
              <div style="color:#fecaca;">Confidence: ${Math.round(selectedIncident.top_confidence * 100)}%</div>
            </div>
          `,
          iconSize: [148, 40],
          iconAnchor: [-20, 20],
        });
        L.marker([lat, lng], { icon: calloutIcon, zIndexOffset: 880, interactive: false }).addTo(lg);
      }
    }
  }, [topology, nodeMap, candidateRankMap, selectedIncident, highlightedEdgeId, visibility, onSelectEdge]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !selectedIncident) return;
    const node = nodeMap[selectedIncident.lca_node_id];
    if (node) map.panTo([node.lat, node.lng], { animate: true, duration: 0.45 });
  }, [selectedIncident?.id]);

  return (
    <div className="gf-map-frame">
      <div ref={containerRef} className="gf-map-host" />

      <div className="gf-map-legend">
        <div className="gf-legend-item">
          <span className="gf-legend-dot" style={{ background: "#10b981" }} /> Substation
        </div>
        <div className="gf-legend-item">
          <span className="gf-legend-sq" style={{ background: "#3b82f6" }} /> Transformer
        </div>
        <div className="gf-legend-item">
          <span className="gf-legend-dot" style={{ background: "#cbd5e1", width: 7, height: 7 }} /> Meter Section
        </div>
        <div className="gf-legend-item">
          <span className="gf-legend-bar" style={{ background: "#f59e0b" }} /> Feeder
        </div>
        <div className="gf-legend-item">
          <span style={{ color: "#ef4444", fontSize: 12, lineHeight: 1 }}>▲</span> Fault (Possible)
        </div>
      </div>

      <div className="gf-map-layer-pill">
        {onChangeBasemap && (
          <select
            className="gf-select"
            value={basemap}
            onChange={(e) => onChangeBasemap(e.target.value as MapBasemap)}
            style={{ background: "rgba(8,17,36,0.92)", padding: "5px 9px", fontSize: 11.5 }}
          >
            <option value="dark">Dark Canvas</option>
            <option value="satellite">Satellite</option>
            <option value="street">Street Map</option>
            <option value="schematic">Schematic</option>
          </select>
        )}
        <button
          className="gf-btn sm"
          style={{ background: "rgba(8,17,36,0.92)" }}
          onClick={() => mapRef.current?.setView([12.950, 77.640], compact ? 12 : 13, { animate: true })}
          title="Center grid"
        >
          <LocateFixed size={13} />
        </button>
      </div>
    </div>
  );
};
