import React from "react";
import { api, post,  } from "../api";
import { useApp } from "../App";
import { Card } from "../components/ui";

type Cfg = Record<string, any>;

export default function Settings() {
  const { status, toast, refresh } = useApp();
  const [advanced, setAdvanced] = React.useState(() => localStorage.getItem("titan.mode") === "advanced");
  const [cfg, setCfg] = React.useState<Cfg>({});
  const [dirty, setDirty] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [name, setName] = React.useState("custom");

  React.useEffect(() => {
    if (status?.config && !dirty) setCfg(status.config);
  }, [status?.config, dirty]);

  const set = (k: string, v: any) => {
    setCfg((c) => ({ ...c, [k]: v }));
    setDirty(true);
  };

  const apply = async () => {
    setBusy(true);
    try {
      await post("/api/engine/restart", { config: cfg });
      toast("Engine restarting with the new configuration", "ok");
      setDirty(false);
      refresh();
    } catch (e: any) {
      toast(String(e.message || e), "error");
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    try {
      await post("/api/configs/save", { name, profile: "CUSTOM", config: cfg });
      toast("Configuration saved", "ok");
    } catch (e: any) {
      toast(String(e.message || e), "error");
    }
  };

  const toggleMode = () => {
    const next = !advanced;
    setAdvanced(next);
    localStorage.setItem("titan.mode", next ? "advanced" : "simple");
  };

  const num = (k: string, label: string, min?: number, max?: number, step = 1) => (
    <div className="field">
      <label>{label}</label>
      <input type="number" value={cfg[k] ?? 0} min={min} max={max} step={step}
        onChange={(e) => set(k, Number(e.target.value))} />
    </div>
  );

  return (
    <div className="col" style={{ gap: 16 }}>
      <Card title="Mode" right={
        <span className={`switch ${advanced ? "on" : ""}`} onClick={toggleMode}>
          <span className="track"><span className="thumb" /></span>
          <span className="small">{advanced ? "Advanced" : "Simple"}</span>
        </span>
      }>
        <p className="small muted">
          Simple mode surfaces context length and profile only. Advanced mode exposes the full memory,
          scheduling and I/O configuration used by the engine.
        </p>
      </Card>

      <Card title="Context and memory">
        <div className="grid cols-3">
          <div className="field">
            <label>Context length (tokens)</label>
            <select value={cfg.ctx_size ?? 32768} onChange={(e) => set("ctx_size", Number(e.target.value))}>
              {[4096, 8192, 16384, 32768, 49152, 65536, 81920, 100000].map((c) => (
                <option key={c} value={c}>{c.toLocaleString()}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>KV cache K</label>
            <select value={cfg.cache_type_k ?? "q8_0"} onChange={(e) => set("cache_type_k", e.target.value)}>
              {["f16", "q8_0", "q5_1", "q4_1"].map((c) => <option key={c}>{c}</option>)}
            </select>
          </div>
          <div className="field">
            <label>KV cache V</label>
            <select value={cfg.cache_type_v ?? "q8_0"} onChange={(e) => set("cache_type_v", e.target.value)}>
              {["f16", "q8_0", "q5_1", "q4_1"].map((c) => <option key={c}>{c}</option>)}
            </select>
          </div>
          {num("n_gpu_layers", "GPU layers (99 = all)", 0, 200)}
          {num("n_cpu_moe", "MoE layers kept on CPU", 0, 40)}
          {num("parallel", "Parallel slots", 1, 4)}
        </div>
      </Card>

      {advanced && (
        <Card title="Advanced engine">
          <div className="grid cols-4">
            {num("batch_size", "Batch size", 64, 8192)}
            {num("ubatch_size", "Micro-batch", 32, 2048)}
            {num("threads", "CPU threads", 1, 32)}
            {num("threads_batch", "Batch threads", 1, 32)}
            <div className="field">
              <label>Flash attention</label>
              <select value={String(cfg.flash_attn)} onChange={(e) => set("flash_attn", e.target.value === "true")}>
                <option value="true">on</option>
                <option value="false">off</option>
              </select>
            </div>
            <div className="field">
              <label>mmap</label>
              <select value={String(!cfg.no_mmap)} onChange={(e) => set("no_mmap", e.target.value !== "true")}>
                <option value="true">enabled (file backed)</option>
                <option value="false">disabled (explicit reads)</option>
              </select>
            </div>
            <div className="field">
              <label>mlock</label>
              <select value={String(!!cfg.mlock)} onChange={(e) => set("mlock", e.target.value === "true")}>
                <option value="false">off</option>
                <option value="true">on</option>
              </select>
            </div>
            <div className="field">
              <label>auto-fit</label>
              <select value={String(!!cfg.fit)} onChange={(e) => set("fit", e.target.value === "true")}>
                <option value="false">off (explicit)</option>
                <option value="true">on</option>
              </select>
            </div>
          </div>
          <p className="tiny faint" style={{ marginTop: 10 }}>
            TITAN passes these values to llama.cpp unchanged; TITAN LAB is the reliable way to find good
            values because it measures each combination on this machine.
          </p>
        </Card>
      )}

      <Card title="Apply">
        <div className="row wrap">
          <button className="btn primary" disabled={busy} onClick={apply}>
            {busy ? "Restarting…" : "Apply and restart engine"}
          </button>
          <input type="text" style={{ width: 180 }} value={name} onChange={(e) => setName(e.target.value)} />
          <button className="btn" onClick={save}>Save configuration</button>
          <div className="spacer" />
          <button className="btn ghost" onClick={() => { setCfg(status?.config || {}); setDirty(false); }}>Revert</button>
        </div>
        {dirty && <div className="tiny" style={{ color: "var(--amber)", marginTop: 8 }}>Unsaved changes</div>}
      </Card>

      <Card title="OpenAI-compatible API">
        <pre className="mono small" style={{ background: "#0a0c11", border: "1px solid var(--border)", borderRadius: 10, padding: 14, overflowX: "auto" }}>
{`curl http://localhost:1234/v1/chat/completions \\
  -H "Content-Type: application/json" \\
  -d '{
    "model": "${(status?.model_file || "local-model").split(/[\\\\/]/).pop() || "local-model"}",
    "messages": [{"role": "user", "content": "Hello"}],
    "stream": true
  }'`}
        </pre>
        <p className="tiny faint" style={{ marginTop: 8 }}>
          Endpoints: /v1/models, /v1/chat/completions, /v1/completions, /health, /status, /metrics.
          Requests are serialised so shared SSM and KV state can never be corrupted by concurrent clients.
        </p>
      </Card>
    </div>
  );
}
