import React from "react";
import { api, fmtBytes, post,  } from "../api";
import { useApp } from "../App";
import { Card, KV, Pill } from "../components/ui";

export default function Lab() {
  const { status, tele, toast, refresh, loadEngine } = useApp();
  const [state, setState] = React.useState<any>(null);
  const [runs, setRuns] = React.useState<any[]>([]);
  const [configs, setConfigs] = React.useState<any[]>([]);
  const [ctx, setCtx] = React.useState(32768);
  const [busy, setBusy] = React.useState(false);
  const [ladder, setLadder] = React.useState<any>(null);

  const load = React.useCallback(async () => {
    try {
      const [s, r, c] = await Promise.all([api("/api/lab/state"), api("/api/lab/runs?limit=400"), api("/api/context/state")]);
      setState(s);
      setRuns(r.runs || []);
      setConfigs(r.configs || []);
      setLadder(c);
    } catch {
      /* ignore */
    }
  }, []);

  const [customCtx, setCustomCtx] = React.useState(65536);
  const [customBusy, setCustomBusy] = React.useState(false);

  React.useEffect(() => { load(); }, [load]);
  React.useEffect(() => {
    const id = setInterval(load, 2000);
    return () => clearInterval(id);
  }, [load]);

  const start = async () => {
    setBusy(true);
    try {
      await post("/api/lab/start", { ctx, budget_s: 5400 });
      toast("Automatic optimization started — the engine restarts for every candidate", "ok");
      refresh();
    } catch (e: any) {
      toast(String(e.message || e), "error");
    } finally {
      setBusy(false);
    }
  };
  const stop = async () => {
    await post("/api/lab/stop");
    toast("Stop requested — the current trial will finish first");
  };

  const loadCustom = async () => {
    if (!Number.isFinite(customCtx) || customCtx < 1024 || customCtx > 1048576) {
      toast("ctx_size must be 1024–1,048,576", "error");
      return;
    }
    if (customCtx > 200000) {
      const confirm = window.confirm(
        `WARNING: ${customCtx.toLocaleString()} context requires >20GB VRAM. ` +
        "On your 16GB RX 7800 XT this will likely OOM or fallback to CPU.\n\n" +
        "Recommended max: 131,072 tokens.\n\nContinue anyway?"
      );
      if (!confirm) return;
    }
    setCustomBusy(true);
    try {
      const res = await post("/api/context/custom", { ctx_size: customCtx });
      toast(`Engine reloading at ${customCtx.toLocaleString()} context`, "ok");
      refresh();
    } catch (e: any) {
      toast(String(e.message || e), "error");
    } finally {
      setCustomBusy(false);
    }
  };

  const decodeRuns = runs.filter((r) => r.phase === "decode");
  const best = decodeRuns.slice().sort((a, b) => (b.decode_tps || 0) - (a.decode_tps || 0))[0];
  const steps: string[] = state?.steps || [];
  const done = state?.steps_done || 0;

  return (
    <div className="col" style={{ gap: 16 }}>
      <div className="grid cols-4">
        <Card tight title="Current experiment">
          <div className="kpi" style={{ fontSize: 16 }}>{state?.active ? state.phase : "idle"}</div>
          <div className="tiny faint" style={{ marginTop: 4 }}>{state?.message || "no experiment running"}</div>
        </Card>
        <Card tight title="Best decode">
          <div className="kpi" style={{ color: "var(--green)" }}>{best ? Number(best.decode_tps).toFixed(2) : "—"} <small>tok/s</small></div>
          <div className="tiny faint" style={{ marginTop: 4 }}>{best?.config_id || "not measured yet"}</div>
        </Card>
        <Card tight title="GPU / VRAM">
          <div className="kpi" style={{ fontSize: 16 }}>{fmtBytes(tele?.vram_dedicated_bytes || 0)}</div>
          <div className="tiny faint" style={{ marginTop: 4 }}>
            {(tele?.gpu_util_percent ?? 0).toFixed(0)}% util · {fmtBytes(tele?.ram_used_bytes || 0)} RAM used
          </div>
        </Card>
        <Card tight title="Engine">
          <div className="kpi" style={{ fontSize: 16 }}>{status?.engine?.state}</div>
          <div className="tiny faint" style={{ marginTop: 4 }}>{status?.engine?.ready ? "serving" : (status?.model_file ? String(status.model_file).split(/[\\/]/).pop() : "idle")}</div>
        </Card>
      </div>

      <Card title="Load custom context" right={
        <Pill tone={customBusy ? "ok" : "muted"}>{customBusy ? "reloading…" : "ready"}</Pill>
      }>
        <div className="row wrap" style={{ alignItems: "flex-end" }}>
          <div className="field" style={{ width: 220 }}>
            <label>Context size (tokens)</label>
            <input type="number" value={customCtx} min={1024} max={1048576} step={1024}
              onChange={(e) => setCustomCtx(Number(e.target.value))}
              style={{ width: "100%", boxSizing: "border-box" }} />
          </div>
          <div className="field" style={{ width: 120 }}>
            <label>Headroom</label>
            <input type="number" value={8192} min={1024} max={32768} step={1024} disabled
              style={{ width: "100%", boxSizing: "border-box", opacity: 0.5 }} />
          </div>
          <div className="spacer" />
          <button className="btn primary" disabled={customBusy || state?.active} onClick={loadCustom}>Load model</button>
          <div className="tiny faint" style={{ maxWidth: 280 }}>
            Engine restarts with your context size. VRAM usage scales with context.
          </div>
        </div>
        {customCtx > 200000 && (
          <div className="row" style={{ marginTop: 10, padding: "8px 10px", background: "rgba(240,100,100,0.15)", border: "1px solid var(--red)", borderRadius: 8 }}>
            <span className="tiny" style={{ color: "var(--red)", fontWeight: 600 }}>⚠ WARNING:</span>
            <span className="tiny" style={{ marginLeft: 8 }}>
              {customCtx.toLocaleString()} context requires {"&gt;"}20GB VRAM. Your 16GB GPU may OOM or fallback to CPU.
              <br />Recommended max: 131,072 tokens (~15.7 GB VRAM).
            </span>
          </div>
        )}
        <p className="small muted" style={{ marginTop: 10 }}>
          Stage A varies how many layers keep their MoE experts on the GPU, Stage B varies KV cache precision,
          Stage C the prompt micro-batch and Stage D the CPU thread count. Each candidate loads the real model,
          is rejected if it fails to load or drifts numerically, and every measurement is stored.
        </p>
        {steps.length > 0 && (
          <div style={{ marginTop: 14 }}>
            <div className="row" style={{ marginBottom: 8 }}>
              <div className="label">progress</div>
              <div className="spacer" />
              <span className="tiny faint">{Math.min(done, steps.length)} / {steps.length}</span>
            </div>
            <div className="bar"><span style={{ width: `${(Math.min(done, steps.length) / steps.length) * 100}%`, background: "linear-gradient(90deg,#7c9cff,#b98cff)" }} /></div>
            <div className="steps" style={{ marginTop: 10, maxHeight: 260, overflowY: "auto" }}>
              {steps.map((s, i) => (
                <div key={s} className={`step ${i === done && state?.active ? "active" : i < done ? "done" : ""}`}>
                  <span className="idx">{i + 1}</span>
                  <span>{s}</span>
                  <div className="spacer" />
                  {i < done ? <span className="tiny faint">done</span> : i === done && state?.active ? <span className="tiny">running…</span> : null}
                </div>
              ))}
            </div>
          </div>
        )}
      </Card>

      <div className="split">
        <Card title="Recent trials">
          {decodeRuns.length === 0 ? (
            <div className="small muted">No trials yet. Start the optimizer, or run <span className="code-inline">python titan.py bench-context</span>.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead><tr><th>Config</th><th>Decode</th><th>Prefill</th><th>Peak VRAM</th><th>Peak RAM</th><th>Quality</th></tr></thead>
                <tbody>
                  {decodeRuns.slice(0, 60).map((r) => (
                    <tr key={r.id}>
                      <td className="mono tiny">{r.config_id}</td>
                      <td>{Number(r.decode_tps || 0).toFixed(2)} tok/s</td>
                      <td>{Number(r.prefill_tps || 0).toFixed(0)}</td>
                      <td>{fmtBytes(r.peak_vram)}</td>
                      <td>{fmtBytes(r.peak_ram)}</td>
                      <td>{r.ok ? (r.mean_logprob != null ? Number(r.mean_logprob).toFixed(3) : "ok") : <span style={{ color: "var(--red)" }}>rejected</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
        <Card title="Saved configurations">
          {configs.length === 0 ? (
            <div className="small muted">No configuration has been saved yet.</div>
          ) : (
            <div className="col" style={{ gap: 8 }}>
              {configs.map((c) => (
                <div key={c.id} className="row" style={{ padding: "8px 10px", border: "1px solid var(--border-soft)", borderRadius: 9 }}>
                  <div>
                    <div style={{ fontWeight: 600 }}>{c.profile}</div>
                    <div className="tiny faint mono">{c.name} · {Number(c.score).toFixed(2)} tok/s</div>
                  </div>
                  <div className="spacer" />
                  <button className="btn sm" onClick={() => loadEngine({ config: JSON.parse(c.json) })}>Load</button>
                </div>
              ))}
            </div>
          )}
          <div className="row" style={{ marginTop: 12 }}>
            <a className="btn sm ghost" href="/api/lab/export.json" download>JSON</a>
            <a className="btn sm ghost" href="/api/lab/export.csv" download>CSV</a>
          </div>
        </Card>
      </div>

      <Card title="Best configuration" right={<span className="tiny faint">applied by the Load button</span>}>
        {best ? (
          <KV rows={[
            ["label", best.config_id],
            ["decode", `${Number(best.decode_tps).toFixed(2)} tok/s`],
            ["prefill", `${Number(best.prefill_tps).toFixed(0)} tok/s`],
            ["peak VRAM", fmtBytes(best.peak_vram)],
            ["peak RAM", fmtBytes(best.peak_ram)],
            ["quality logprob", best.mean_logprob != null ? Number(best.mean_logprob).toFixed(4) : "—"],
            ["config", <span className="tiny">{best.config_json}</span>],
          ]} />
        ) : <div className="small muted">No measured configuration yet.</div>}
      </Card>

      <Card title="100K context ladder" right={
        <Pill tone={ladder?.active ? "ok" : "muted"}>{ladder?.active ? "running" : "idle"}</Pill>
      }>
        <p className="small muted">
          Loads the model once at 100,000 context and ingests progressively longer prompts (4K → 100K),
          planting a unique code at the very start of each. Success means the model still returns that code,
          which proves the earliest context survived attention and recurrent state.
        </p>
        <div className="row" style={{ marginTop: 10 }}>
          <button className="btn primary" disabled={ladder?.active || state?.active}
            onClick={async () => {
              try {
                await post("/api/context/start", { levels: [4096, 8192, 16384, 32768, 49152, 65536, 81920, 100000] });
                toast("Context ladder started — the engine will be reloaded at 100K", "ok");
              } catch (e: any) { toast(String(e.message || e), "error"); }
            }}>
            Run 4K → 100K ladder
          </button>
          <button className="btn danger" disabled={!ladder?.active} onClick={() => post("/api/context/stop")}>Stop</button>
          <div className="spacer" />
          {ladder?.max_stable ? <span className="pill ok"><span className="dot" />max stable {ladder.max_stable.toLocaleString()}</span> : null}
        </div>
        {ladder?.active && (
          <div style={{ marginTop: 12 }}>
            <div className="row"><span className="label">{ladder.message}</span><div className="spacer" />
              <span className="tiny faint">{(ladder.done || []).length} / {(ladder.levels || []).length}</span></div>
            <div className="bar" style={{ marginTop: 6 }}>
              <span style={{ width: `${((ladder.done || []).length / Math.max(1, (ladder.levels || []).length)) * 100}%`, background: "linear-gradient(90deg,#3ddc97,#57d4e8)" }} />
            </div>
          </div>
        )}
        {(ladder?.done || []).length > 0 && (
          <div className="table-wrap" style={{ marginTop: 12 }}>
            <table>
              <thead><tr><th>target</th><th>prompt tokens</th><th>prefill tok/s</th><th>decode tok/s</th><th>TTFT</th><th>needle</th></tr></thead>
              <tbody>
                {ladder.done.map((r: any, i: number) => (
                  <tr key={i}>
                    <td>{(r.ctx_target || 0).toLocaleString()}</td>
                    <td>{r.prompt_tokens}</td>
                    <td>{Number(r.prefill_tps || 0).toFixed(0)}</td>
                    <td>{Number(r.decode_tps || 0).toFixed(2)}</td>
                    <td>{(Number(r.ttft_ms || 0) / 1000).toFixed(2)} s</td>
                    <td>{r.needle_ok ? <Pill tone="ok">found</Pill> : <Pill tone="bad">lost</Pill>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
