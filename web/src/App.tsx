import React from "react";
import { api, post, useInterval, useTelemetry, Json } from "./api";
import Chat from "./pages/Chat";
import Models from "./pages/Models";
import Brain from "./pages/Brain";
import Performance from "./pages/Performance";
import Lab from "./pages/Lab";
import Hardware from "./pages/Hardware";
import Settings from "./pages/Settings";
import Logs from "./pages/Logs";

const NAV = [
  { id: "chat", label: "Chat" },
  { id: "models", label: "Models" },
  { id: "brain", label: "TITAN BRAIN" },
  { id: "performance", label: "Performance" },
  { id: "lab", label: "TITAN LAB" },
  { id: "hardware", label: "Hardware" },
  { id: "settings", label: "Settings" },
  { id: "logs", label: "Logs" },
] as const;
type PageId = (typeof NAV)[number]["id"];

const TITLES: Record<PageId, [string, string]> = {
  chat: ["Chat", "Local model · llama.cpp · Vulkan"],
  models: ["Models", "Model files, validation and load control"],
  brain: ["TITAN BRAIN", "Tensor residency across VRAM, RAM and NVMe"],
  performance: ["Performance", "Measured throughput and resource usage"],
  lab: ["TITAN LAB", "Automated configuration experiments"],
  hardware: ["Hardware", "Detected devices and live counters"],
  settings: ["Settings", "Engine configuration"],
  logs: ["Logs", "Engine output and system events"],
};

export type Toast = { id: number; text: string; kind: "ok" | "error" | "info" };
export type AppCtx = {
  status: Json | null;
  tele: Json | null;
  refresh: () => Promise<void>;
  loadEngine: (extra?: Json) => Promise<void>;
  stopEngine: () => Promise<void>;
  toast: (text: string, kind?: Toast["kind"]) => void;
  go: (p: PageId) => void;
};

export const Ctx = React.createContext<AppCtx>(null as unknown as AppCtx);
export const useApp = () => React.useContext(Ctx);

function Icon({ name }: { name: string }) {
  const paths: Record<string, React.ReactNode> = {
    chat: <path d="M3 5.5A2.5 2.5 0 0 1 5.5 3h9A2.5 2.5 0 0 1 17 5.5v6A2.5 2.5 0 0 1 14.5 14H8l-5 3V5.5Z" />,
    models: <path d="M3 6h14M3 12h14M3 18h9" />,
    brain: <path d="M7 4h6l3 3v9l-3 3H7l-3-3V7l3-3Zm0 4h6M7 12h6M7 16h3" />,
    performance: <path d="M3 17l4-6 3 3 5-8 2 3" />,
    lab: <path d="M7 3v5L3 17h14L13 8V3M5 13h10" />,
    hardware: <path d="M4 4h12v12H4zM8 8h4v4H8zM2 8h2M2 12h2M16 8h2M16 12h2M8 2v2M12 2v2M8 16v2M12 16v2" />,
    settings: <path d="M9 3h2l.4 2a5 5 0 0 1 1.6.9l1.9-.7 1.4 1.4-.7 1.9c.4.5.7 1 .9 1.6l2 .4v2l-2 .4a5 5 0 0 1-.9 1.6l.7 1.9-1.4 1.4-1.9-.7a5 5 0 0 1-1.6.9L11 21H9l-.4-2a5 5 0 0 1-1.6-.9l-1.9.7-1.4-1.4.7-1.9a5 5 0 0 1-.9-1.6L1 11V9l2-.4a5 5 0 0 1 .9-1.6l-.7-1.9 1.4-1.4 1.9.7A5 5 0 0 1 8.6 5L9 3Z" />,
    logs: <path d="M4 4h12v14H4zM7 8h6M7 11h6M7 14h4" />,
  };
  return (
    <svg className="ico" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5"
      strokeLinecap="round" strokeLinejoin="round">
      {paths[name] ?? null}
    </svg>
  );
}

export default function App() {
  const [page, setPage] = React.useState<PageId>(() => {
    const h = location.hash.replace("#/", "") as PageId;
    return NAV.some((n) => n.id === h) ? h : "chat";
  });
  const [status, setStatus] = React.useState<Json | null>(null);
  const [toasts, setToasts] = React.useState<Toast[]>([]);
  const { data: wsData } = useTelemetry();

  const toast = React.useCallback((text: string, kind: Toast["kind"] = "info") => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, text, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 5200);
  }, []);

  const refresh = React.useCallback(async () => {
    try {
      const s = await api<Json>("/api/status");
      setStatus(s);
    } catch {
      /* gateway restarting */
    }
  }, []);

  React.useEffect(() => { refresh(); }, [refresh]);
  useInterval(refresh, 2500);

  React.useEffect(() => {
    const onHash = () => {
      const h = location.hash.replace("#/", "") as PageId;
      if (NAV.some((n) => n.id === h)) setPage(h);
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const go = (p: PageId) => { location.hash = `#/${p}`; setPage(p); };

  const loadEngine = React.useCallback(async (extra: Json = {}) => {
    try {
      await post("/api/engine/load", extra);
      toast("Loading model — watch the Logs tab or TITAN BRAIN", "ok");
      setTimeout(refresh, 1500);
    } catch (e: any) {
      toast(String(e.message || e), "error");
    }
  }, [refresh, toast]);

  const stopEngine = React.useCallback(async () => {
    try {
      await post("/api/engine/stop");
      toast("Engine stopped");
      refresh();
    } catch (e: any) {
      toast(String(e.message || e), "error");
    }
  }, [refresh, toast]);

  const enginesState = status?.engine?.state ?? "unknown";
  const ready = !!status?.engine?.ready;
  const tele = (wsData?.telemetry as Json | undefined) ?? (status?.telemetry as Json | undefined) ?? null;
  const tone = ready ? "ok" : enginesState === "error" ? "bad" : enginesState === "loading" ? "warn" : "muted";
  const ctx: AppCtx = { status, tele, refresh, loadEngine, stopEngine, toast, go };
  const [title, sub] = TITLES[page];

  return (
    <Ctx.Provider value={ctx}>
      <div className="app">
        <aside className="sidebar">
          <div className="brand">
            <div className="brand-mark">T</div>
            <div>
              <div className="brand-name">TITAN LAYER</div>
              <div className="brand-sub">Local inference</div>
            </div>
          </div>
          {NAV.map((n) => (
            <button key={n.id} className={`nav-item ${page === n.id ? "active" : ""}`} onClick={() => go(n.id)}>
              <Icon name={n.id} />
              <span>{n.label}</span>
            </button>
          ))}
          <div className="nav-spacer" />
          <div className="nav-foot">
            <div className="row" style={{ justifyContent: "space-between", marginBottom: 4 }}>
              <span className={`pill ${tone}`}><span className="dot" />{enginesState}</span>
            </div>
            <div style={{ fontFamily: "var(--mono)", fontSize: 10.5 }}>
              {status?.config?.ctx_size ? `ctx ${status.config.ctx_size.toLocaleString()}` : ""}
              {status?.telemetry ? ` · ${(status.telemetry.ram_available_bytes / 1024 ** 3).toFixed(1)} GB free` : ""}
            </div>
          </div>
        </aside>

        <main className="main">
          <header className="topbar">
            <div>
              <h1>{title}</h1>
              <div className="sub">{sub}</div>
            </div>
            <div className="topbar-right">
              {status?.last_request?.timings?.predicted_per_second ? (
                <span className="pill mono">{status.last_request.timings.predicted_per_second.toFixed(1)} tok/s</span>
              ) : null}
              <span className="pill mono" title="Context length">
                {(status?.config?.ctx_size || 0).toLocaleString()} ctx
              </span>
              {ready ? (
                <button className="btn sm danger" onClick={stopEngine}>Stop engine</button>
              ) : (
                <button className="btn sm primary" onClick={() => loadEngine()} disabled={enginesState === "loading"}>
                  {enginesState === "loading" ? "Loading…" : "Load model"}
                </button>
              )}
            </div>
          </header>

          <div className="content">
            {page === "chat" && <Chat />}
            {page === "models" && <Models />}
            {page === "brain" && <Brain />}
            {page === "performance" && <Performance />}
            {page === "lab" && <Lab />}
            {page === "hardware" && <Hardware />}
            {page === "settings" && <Settings />}
            {page === "logs" && <Logs />}
          </div>
        </main>

        <div className="toast">
          {toasts.map((t) => (
            <div key={t.id} className={`item ${t.kind}`}>{t.text}</div>
          ))}
        </div>
      </div>
    </Ctx.Provider>
  );
}
