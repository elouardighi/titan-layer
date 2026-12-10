import React from "react";
import { api, fmtBytes,  } from "../api";
import { useApp } from "../App";
import { Card, KV, Pill, Sparkline, Stat } from "../components/ui";

export default function Performance() {
  const { status, tele } = useApp();
  const [runs, setRuns] = React.useState<any[]>([]);
  const [exp, setExp] = React.useState<any[]>([]);
  const [hist, setHist] = React.useState<{ tps: number[]; vram: number[]; disk: number[]; ram: number[] }>(
    { tps: [], vram: [], disk: [], ram: [] }
  );

  React.useEffect(() => {
    const load = async () => {
      try {
        const r = await api("/api/lab/runs?limit=300");
        setRuns(r.runs || []);
        setExp(r.experiments || []);
      } catch { /* ignore */ }
    };
    load();
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, []);

  React.useEffect(() => {
    if (!tele) return;
    setHist((h) => {
      const tps = status?.last_request?.timings?.predicted_per_second;
      const next = {
        tps: [...h.tps, tps ?? 0].slice(-90),
        vram: [...h.vram, tele.vram_dedicated_bytes || 0].slice(-90),
        disk: [...h.disk, tele.disk_read_bps || 0].slice(-90),
        ram: [...h.ram, tele.ram_used_bytes || 0].slice(-90),
      };
      return next;
    });
  }, [tele, status?.last_request?.timings?.predicted_per_second]);

  const ctxRuns = runs.filter((r) => r.phase === "context").sort((a, b) => a.ctx_target - b.ctx_target);
  const last = status?.last_request?.timings;
  const vramCap = (status?.hardware?.vram_total_mib || 16368) * 1024 * 1024;

  return (
    <div className="col" style={{ gap: 16 }}>
      <div className="grid cols-4">
        <Stat label="Decode (last request)" value={last?.predicted_per_second ? last.predicted_per_second.toFixed(2) : "—"} sub="tokens / second"
          accent="var(--green)" />
        <Stat label="Prefill (last request)" value={last?.prompt_per_second ? Math.round(last.prompt_per_second).toLocaleString() : "—"} sub="tokens / second" />
        <Stat label="Time to first token" value={last?.prompt_ms ? `${(last.prompt_ms / 1000).toFixed(2)} s` : "—"} sub="measured prefill" />
        <Stat label="VRAM dedicated" value={fmtBytes(tele?.vram_dedicated_bytes)} sub={`of ${fmtBytes(vramCap)} · GPU ${tele?.gpu_util_percent?.toFixed(0) ?? 0}%`} />
      </div>

      <div className="grid cols-2">
        <Card title="Decode throughput" right={<Pill mono>{hist.tps.at(-1)?.toFixed(1) ?? "0"} tok/s</Pill>}>
          <Sparkline values={hist.tps} color="#3ddc97" />
          <div className="tiny faint">Last 90 samples · value from llama.cpp timings</div>
        </Card>
        <Card title="GPU memory" right={<Pill mono>{fmtBytes(tele?.vram_dedicated_bytes)}</Pill>}>
          <Sparkline values={hist.vram} color="#7c9cff" />
          <div className="tiny faint">System-wide dedicated VRAM (PDH counter)</div>
        </Card>
        <Card title="NVMe read" right={<Pill mono>{((tele?.disk_read_bps || 0) / 1e6).toFixed(1)} MB/s</Pill>}>
          <Sparkline values={hist.disk} color="#f0b45f" />
          <div className="tiny faint">Logical disk read bytes/sec on C:</div>
        </Card>
        <Card title="System RAM" right={<Pill mono>{fmtBytes(tele?.ram_used_bytes)}</Pill>}>
          <Sparkline values={hist.ram} color="#57d4e8" />
          <div className="tiny faint">Used physical memory</div>
        </Card>
      </div>

      <Card title="Context ladder" right={<span className="tiny faint">needle-in-haystack retrieval at the start of the prompt</span>}>
        {ctxRuns.length === 0 ? (
          <div className="small muted">
            No context runs recorded yet. Start the ladder below, or run <span className="code-inline">python titan.py bench-context</span>.
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Target</th><th>Prompt tokens</th><th>Prefill tok/s</th><th>Decode tok/s</th><th>TTFT</th><th>Peak VRAM</th><th>NVMe peak</th><th>Needle</th></tr>
              </thead>
              <tbody>
                {ctxRuns.map((r) => (
                  <tr key={r.id}>
                    <td>{(r.ctx_target || 0).toLocaleString()}</td>
                    <td>{r.prompt_tokens}</td>
                    <td>{Number(r.prefill_tps || 0).toFixed(0)}</td>
                    <td>{Number(r.decode_tps || 0).toFixed(2)}</td>
                    <td>{(Number(r.ttft_ms || 0) / 1000).toFixed(2)} s</td>
                    <td>{fmtBytes(r.peak_vram)}</td>
                    <td>{((r.peak_disk || 0) / 1e6).toFixed(1)} MB/s</td>
                    <td>{r.needle_ok === 1 ? <Pill tone="ok">found</Pill> : r.needle_ok === 0 ? <Pill tone="bad">lost</Pill> : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <div className="grid cols-2">
        <Card title="Last request">
          {last ? (
            <KV rows={[
              ["prompt tokens", last.prompt_n],
              ["prompt time", `${(last.prompt_ms / 1000).toFixed(2)} s`],
              ["predicted tokens", last.predicted_n],
              ["predicted time", `${(last.predicted_ms / 1000).toFixed(2)} s`],
              ["prefill", `${Math.round(last.prompt_per_second)} tok/s`],
              ["decode", `${last.predicted_per_second.toFixed(2)} tok/s`],
            ]} />
          ) : <div className="small muted">No request measured in this session yet.</div>}
        </Card>
        <Card title="Export">
          <p className="small muted">Every run is stored in SQLite with its exact configuration.</p>
          <div className="row" style={{ marginTop: 10 }}>
            <a className="btn sm" href="/api/lab/export.json" download>Download JSON</a>
            <a className="btn sm" href="/api/lab/export.csv" download>Download CSV</a>
          </div>
          <div className="tiny faint" style={{ marginTop: 10 }}>{runs.length} runs · {exp.length} experiments recorded</div>
        </Card>
      </div>
    </div>
  );
}
