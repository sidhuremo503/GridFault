import {
  AlertTriangle,
  BarChart3,
  ChevronDown,
  FileText,
  GitFork,
  Home,
  Map as MapIcon,
  Radio,
  RotateCcw,
  Settings,
  ShieldAlert,
  Sparkles,
  WifiOff,
  Zap,
} from "lucide-react";
import React, { useEffect, useRef, useState } from "react";

export type NavPage = "dashboard" | "map" | "incidents" | "analytics" | "reports" | "settings";

interface SidebarProps {
  page: NavPage;
  activeIncidentCount: number;
  engineBackend: string;
  topologyVersion: number;
  onNavigate: (p: NavPage) => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  page,
  activeIncidentCount,
  engineBackend,
  topologyVersion,
  onNavigate,
}) => {
  const items: { id: NavPage; label: string; icon: React.ReactNode; badge?: number }[] = [
    { id: "dashboard", label: "Dashboard", icon: <Home size={16} /> },
    { id: "map", label: "Grid Map", icon: <MapIcon size={16} /> },
    { id: "incidents", label: "Incidents", icon: <AlertTriangle size={16} />, badge: activeIncidentCount },
    { id: "analytics", label: "Analytics", icon: <BarChart3 size={16} /> },
    { id: "reports", label: "Reports", icon: <FileText size={16} /> },
    { id: "settings", label: "Settings", icon: <Settings size={16} /> },
  ];

  return (
    <aside className="gf-sidebar">
      <div className="gf-brand">
        <div className="gf-bolt">
          <Zap size={18} fill="currentColor" />
        </div>
        <div>
          <div className="gf-brand-title">GridFault</div>
          <div className="gf-brand-sub">Fault Localisation</div>
        </div>
      </div>

      <nav className="gf-nav">
        {items.map((it) => (
          <button
            key={it.id}
            className={`gf-nav-btn ${page === it.id ? "active" : ""}`}
            onClick={() => onNavigate(it.id)}
          >
            {it.icon}
            <span>{it.label}</span>
            {it.badge !== undefined && it.badge > 0 && <span className="gf-nav-badge">{it.badge}</span>}
          </button>
        ))}
      </nav>

      <div className="gf-sidebar-footer">
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 4 }}>
          <strong style={{ color: "#e2e8f0", fontSize: 11 }}>Read-Only Mode</strong>
          <span className="mono" style={{ color: "#60a5fa", fontSize: 10.5 }}>v{topologyVersion}</span>
        </div>
        <div style={{ color: "#647896", fontSize: 10.5 }}>
          Bengaluru Synthetic Grid
          <br />
          Engine: <span className="mono" style={{ color: "#a5b4fc" }}>{engineBackend}</span>
        </div>
      </div>
    </aside>
  );
};

interface TopbarProps {
  wsConnected: boolean;
  busy: boolean;
  onSimulate: (scenario: string, extra?: Record<string, unknown>) => void;
  onReset: () => void;
}

const _PAGE_META = {
  title: "GridFault Operations Console",
  sub: "Intelligent Electricity Fault Detection & Localisation",
};

export const Topbar: React.FC<TopbarProps> = ({ wsConnected, busy, onSimulate, onReset }) => {
  const [clock, setClock] = useState(() => new Date());
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const id = window.setInterval(() => setClock(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const formattedClock = clock.toLocaleString("en-GB", {
    weekday: "short",
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });

  const fire = (scenario: string, extra?: Record<string, unknown>) => {
    setMenuOpen(false);
    onSimulate(scenario, extra);
  };

  return (
    <header className="gf-topbar">
      <div className="gf-page-heading">
        <div className="gf-page-title">{_PAGE_META.title}</div>
        <div className="gf-page-sub">{_PAGE_META.sub}</div>
      </div>

      <div className="gf-topbar-right">
        <div className="gf-sim-wrap" ref={menuRef}>
          <button
            className="gf-btn primary sm"
            disabled={busy}
            onClick={() => setMenuOpen((o) => !o)}
          >
            <Sparkles size={13} />
            Simulate Fault
            <ChevronDown size={13} />
          </button>
          {menuOpen && (
            <div className="gf-sim-menu">
              <button className="gf-sim-item" onClick={() => fire("SECTION_FAULT")}>
                <span style={{ display: "flex", gap: 8, alignItems: "center" }}><Zap size={13} color="#f87171" /> LT Section Fault</span>
              </button>
              <button className="gf-sim-item" onClick={() => fire("TRANSFORMER_FAULT")}>
                <span style={{ display: "flex", gap: 8, alignItems: "center" }}><ShieldAlert size={13} color="#f87171" /> Transformer Outage</span>
              </button>
              <button className="gf-sim-item" onClick={() => fire("FEEDER_TRIP")}>
                <span style={{ display: "flex", gap: 8, alignItems: "center" }}><AlertTriangle size={13} color="#f87171" /> 11kV Feeder Trip</span>
              </button>
              <button className="gf-sim-item" onClick={() => fire("SINGLE_PHASE_FAULT", { target_phase: "R" })}>
                <span style={{ display: "flex", gap: 8, alignItems: "center" }}><Radio size={13} color="#fbbf24" /> Single-Phase (R)</span>
              </button>
              <button className="gf-sim-item" onClick={() => fire("CONCURRENT_FAULTS")}>
                <span style={{ display: "flex", gap: 8, alignItems: "center" }}><GitFork size={13} color="#60a5fa" /> Concurrent (2 Faults)</span>
              </button>
              <button className="gf-sim-item" onClick={() => fire("NOISY_SECTION_FAULT", { comm_loss_rate: 0.3, false_alarm_rate: 0.08 })}>
                <span style={{ display: "flex", gap: 8, alignItems: "center" }}><WifiOff size={13} color="#fbbf24" /> Noisy 30% Silent</span>
              </button>
              <button className="gf-sim-item" onClick={() => fire("COMMS_LOSS_STORM")}>
                <span style={{ display: "flex", gap: 8, alignItems: "center" }}><WifiOff size={13} color="#94a3b8" /> Comms-Loss Storm</span>
              </button>
              <div className="gf-sim-divider" />
              <button
                className="gf-sim-item"
                onClick={() => {
                  setMenuOpen(false);
                  onReset();
                }}
              >
                <span style={{ display: "flex", gap: 8, alignItems: "center", color: "#4ade80" }}>
                  <RotateCcw size={13} /> Restore &amp; Reset Grid
                </span>
              </button>
            </div>
          )}
        </div>

        <span className="gf-live-chip">
          <span className={`gf-live-dot ${wsConnected ? "" : "off"}`} />
          {wsConnected ? "Live" : "Sync"}
        </span>
        <span className="gf-clock">{formattedClock}</span>
        <div className="gf-avatar" title="Control Room Operator">OP</div>
      </div>
    </header>
  );
};

interface HealthGaugeProps {
  percent: number;
}

export const HealthGauge: React.FC<HealthGaugeProps> = ({ percent }) => {
  const clamped = Math.max(0, Math.min(100, percent));
  const r = 68;
  const halfCirc = Math.PI * r;
  const dashOffset = halfCirc * (1 - clamped / 100);
  const color = clamped >= 95 ? "#22c55e" : clamped >= 85 ? "#f59e0b" : "#ef4444";
  const label = clamped >= 95 ? "Healthy" : clamped >= 85 ? "Degraded" : "Critical";

  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", position: "relative", paddingBottom: 4 }}>
      <svg viewBox="0 0 180 108" style={{ width: "100%", maxWidth: 210, display: "block" }}>
        <path
          d="M 22 92 A 68 68 0 0 1 158 92"
          fill="none"
          stroke="rgba(148,163,184,0.16)"
          strokeWidth="14"
          strokeLinecap="round"
        />
        <path
          d="M 22 92 A 68 68 0 0 1 158 92"
          fill="none"
          stroke={color}
          strokeWidth="14"
          strokeLinecap="round"
          strokeDasharray={halfCirc}
          strokeDashoffset={dashOffset}
          style={{
            transition: "stroke-dashoffset 0.55s ease, stroke 0.3s ease",
            filter: `drop-shadow(0 0 7px ${color}66)`,
          }}
        />
      </svg>
      <div style={{ marginTop: -34, textAlign: "center", paddingBottom: 2 }}>
        <div className="mono" style={{ fontSize: 26, fontWeight: 700, color: "#f8fafc", lineHeight: 1 }}>
          {clamped.toFixed(1)}%
        </div>
        <div style={{ fontSize: 11, color: "#9fb0c9", marginTop: 4 }}>Overall Grid Health ({label})</div>
      </div>
    </div>
  );
};
