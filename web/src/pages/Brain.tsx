import React from "react";
import { api, fmtBytes, post } from "../api";
import { useApp } from "../App";
import { Bar, Card, KV, Pill } from "../components/ui";

type BrainState = any;

export default function Brain() {
  const { status, tele, toast } = useApp();
  const [brain, setBrain] = React.useState<BrainState>(null);
  const [selected, setSelected] = React.useState<number | null>(null);
  const [detail, setDetail] = React.useState<any>(null);
  const [warming, setWarming] = React.useState<any>(null);
  const [probe, setProbe] = React.useState<any>(null);
  const [busy, setBusy] = React.useState(false);

  const load = React.useCallback(async () => {
    try {
      const b = await api("/api/brain");
      setBrain(b);
      setWarming(b.warm);
    } catch {
      /* ignore */
    }
  }, []);

  React.useEffect(() => { load(); }, [load]);
  React.useEffect(() => {
    const id = setInterval(load, 2500);
    return () => clearInterval(id);
  }, [load]);

  const openLayer = async (i: number) => {
    setSelected(i);
    try { setDetail(await api(`/api/brain/layer/${i}`)); }
    catch (e: any) { toast(String(e.message || e), "error"); }
  };

  const doWarm = async (fraction: number) => {
    setBusy(true);
    try {
      const r = await post("/api/brain/warm", { fraction });
      toast(`Warming ${fmtBytes(r.bytes)} of CPU-resident tensors`, "ok");
    } catch (e: any) { toast(String(e.message || e), "error"); }
    finally { setBusy(false); }
  };

  const doProbe = async () => {
    setBusy(true);
    try {
      const r = await post("/api/brain/probe-experts", {});
      setProbe(r);
      toast(`Measured ${r.samples?.length || 0} expert tensors`, "ok");
    } catch (e: any) { toast(String(e.message || e), "error"); }
    finally { setBusy(false); }
  };

  const totals = brain?.totals || { vram: 0, ram: 0, nvme: 0 };
  const weightTotal = Number(brain?.meta?.bytes || 0);
  const vramCap = Number(status?.hardware?.vram_total_mib || 16368) * 1024 * 1024;
  const ramCap = Number(tele?.ram_total_bytes || 16 * 1024 ** 3);
  const diskFree = Number(status?.hardware?.disk?.free_bytes || 0);
  const layers: any[] = brain?.layers || [];
  const expert = brain?.expert || {};
  const engineReady = !!status?.engine?.ready;
  const liveVram = Number(tele?.vram_dedicated_bytes || 0);
  const liveVramProc = Number(tele?.vram_process_bytes || 0);
  const liveRam = Number(tele?.ram_used_bytes || 0);
  const liveRamAvail = Number(tele?.ram_available_bytes || 0);
  const gpuUtil = Number(tele?.gpu_util_percent || 0);
  const activeName = (status?.model_file ? String(status.model_file).split(/[\\/]/).pop() : null) || brain?.meta?.path?.split(/[\\/]/).pop() || "no model";
  const externalRun = !engineReady && liveVram > 256 * 1024 * 1024;
  const vramDisplay = (externalRun && totals.vram === 0) ? liveVram : Number(totals.vram || 0);
  const ramDisplay = (externalRun && totals.ram === 0) ? 0 : Number(totals.ram || 0);

  return (
    <div className="col" style={{ gap: 16 }}>
      <div className="row wrap" style={{ gap: 8 }}>
        <Pill tone={engineReady ? "ok" : "muted"}>{engineReady ? "engine ready" : "engine stopped"}</Pill>
        <Pill tone={brain?.loaded ? "ok" : "bad"}>{brain?.loaded ? "brain loaded" : "brain not loaded"}</Pill>
        {externalRun && <Pill tone="warn">external run using VRAM</Pill>}
        <span className="tiny faint mono" style={{ overflowWrap: "anywhere" }}>{activeName}</span>
      </div>

      <div className="grid cols-4">
        <Card tight title="GPU VRAM (live)">
          <div className="gauge"><span className="v">{fmtBytes(liveVram)}</span><span className="u">of {fmtBytes(vramCap)}</span></div>
          <div style={{ marginTop: 8 }}><Bar kind="vram" value={liveVram} max={vramCap || 1} /></div>
          <div className="tiny faint" style={{ marginTop: 6 }}>{gpuUtil.toFixed(0)}% util · proc {fmtBytes(liveVramProc)}</div>
        </Card>
        <Card tight title="System RAM (live)">
          <div className="gauge"><span className="v">{fmtBytes(liveRam)}</span><span className="u">of {fmtBytes(ramCap)}</span></div>
          <div style={{ marginTop: 8 }}><Bar kind="ram" value={liveRam} max={ramCap || 1} /></div>
          <div className="tiny faint" style={{ marginTop: 6 }}>{fmtBytes(liveRamAvail)} free</div>
        </Card>
        <Card tight title="Model placement">
          <div className="gauge"><span className="v">{fmtBytes(vramDisplay)}</span><span className="u">GPU weights</span></div>
          <div className="tiny faint" style={{ marginTop: 8 }}>
            RAM {fmtBytes(ramDisplay)} · NVMe {fmtBytes(totals.nvme || 0)}
          </div>
          <div className="tiny faint" style={{ marginTop: 4 }}>
            {externalRun ? "placement stale (app engine not owning this run)" : `of ${fmtBytes(weightTotal)} total`}
          </div>
        </Card>
        <Card tight title="NVMe / disk">
          <div className="gauge"><span className="v">{((tele?.disk_read_bps || 0) / 1e6).toFixed(1)}</span><span className="u">MB/s read</span></div>
          <div className="tiny faint" style={{ marginTop: 8 }}>queue {Number(tele?.disk_queue || 0).toFixed(2)} · free {fmtBytes(diskFree)}</div>
        </Card>
      </div>

      <div className="split">
        <Card title="Memory hierarchy" right={<span className="tiny faint">live telemetry</span>}>
          <div className="col" style={{ gap: 14 }}>
            <div>
              <div className="row" style={{ marginBottom: 6 }}>
                <strong style={{ fontSize: 12 }}>L1 — GPU VRAM</strong>
                <div className="spacer" />
                <span className="mono tiny faint">{fmtBytes(liveVram)} / {fmtBytes(vramCap)}</span>
              </div>
              <Bar kind="vram" value={liveVram} max={vramCap || 1} />
              <div className="tiny faint" style={{ marginTop: 4 }}>
                {externalRun ? "External llama-server is using VRAM (bench/other run)." : "Dedicated VRAM used system-wide."}
              </div>
            </div>
            <div>
              <div className="row" style={{ marginBottom: 6 }}>
                <strong style={{ fontSize: 12 }}>L2 — SYSTEM RAM</strong>
                <div className="spacer" />
                <span className="mono tiny faint">{fmtBytes(liveRam)} / {fmtBytes(ramCap)}</span>
              </div>
              <Bar kind="ram" value={liveRam} max={ramCap || 1} />
              <div className="tiny faint" style={{ marginTop: 4 }}>Available {fmtBytes(liveRamAvail)}. Keep below cap to avoid page-thrash.</div>
            </div>
            <div>
              <div className="row" style={{ marginBottom: 6 }}>
                <strong style={{ fontSize: 12 }}>L3 — NVMe</strong>
                <div className="spacer" />
                <span className="mono tiny faint">{fmtBytes(weightTotal)} model · {fmtBytes(diskFree)} free</span>
              </div>
              <Bar kind="nvme" value={weightTotal} max={Math.max(weightTotal + diskFree, 1)} />
              <div className="tiny faint" style={{ marginTop: 4 }}>
                Source GGUF: <span className="mono">{activeName}</span>
              </div>
            </div>

            <div>
              <div className="row" style={{ marginBottom: 6 }}>
                <strong style={{ fontSize: 12 }}>Cache warming</strong>
                <div className="spacer" />
                <span className="tiny faint">{warming?.active ? `${((warming.progress || 0) * 100).toFixed(0)}%` : warming?.rate_mbps ? `${warming.rate_mbps} MB/s` : "idle"}</span>
              </div>
              <div className="bar"><span style={{ width: `${(warming?.progress || 0) * 100}%`, background: "linear-gradient(90deg,#3ddc97,#57d4e8)" }} /></div>
              <div className="row" style={{ marginTop: 8, gap: 8, flexWrap: "wrap" }}>
                <button className="btn sm" disabled={busy || warming?.active || !brain?.loaded} onClick={() => doWarm(1)}>Warm all CPU tensors</button>
                <button className="btn sm ghost" disabled={busy || warming?.active || !brain?.loaded} onClick={() => doWarm(0.5)}>Warm 50%</button>
                <button className="btn sm ghost" disabled={!warming?.active} onClick={() => post("/api/brain/cancel")}>Cancel</button>
                <div className="spacer" />
                <button className="btn sm ghost" disabled={busy || !brain?.loaded} onClick={doProbe} title="Measure real per-expert random reads">Probe expert reads</button>
              </div>
              {warming?.reading && <div className="tiny faint mono" style={{ marginTop: 6, overflowWrap: "anywhere" }}>{warming.reading}</div>}
            </div>
          </div>
        </Card>

        <Card title="Expert cache" right={<Pill tone="muted" mono>{expert.count_per_layer ?? 256} experts/layer</Pill>}>
          <p className="small muted">{expert.note || "Expert tensors are fused; residency is per tensor, not per expert."}</p>
          <div style={{ marginTop: 10 }} className="kv">
            <div className="k">expert bytes</div><div className="v">{fmtBytes(expert.bytes)}</div>
            <div className="k">on GPU (placement)</div><div className="v">{fmtBytes(expert.vram_bytes)}</div>
            <div className="k">on RAM (placement)</div><div className="v">{fmtBytes(Math.max(0, Number(expert.bytes || 0) - Number(expert.vram_bytes || 0)))}</div>
            <div className="k">layers</div><div className="v">{layers.length || "—"}</div>
            <div className="k">tensors</div><div className="v">{brain?.meta?.tensor_count ?? "—"}</div>
          </div>
          {probe?.samples && (
            <div style={{ marginTop: 12 }}>
              <div className="label" style={{ marginBottom: 6 }}>measured per-expert random reads</div>
              <div className="kv">
                <div className="k">median, 8 experts</div><div className="v">{probe.median_layer_ms} ms</div>
                <div className="k">one tensor</div><div className="v">{fmtBytes(probe.samples[0]?.expert_bytes)}</div>
                <div className="k">extrapolated/token</div><div className="v">{probe.estimated_ms_per_token_if_experts_streamed} ms</div>
              </div>
            </div>
          )}
        </Card>
      </div>

      <Card title="Layer residency" right={<span className="tiny faint">click a block for tensor details</span>}>
        {!brain?.loaded || layers.length === 0 ? (
          <div className="small muted">No brain inventory loaded. Start the engine (or let the app load the active model) to populate the residency map.</div>
        ) : (
          <>
            {externalRun && (
              <div className="small muted" style={{ marginBottom: 10 }}>
                A benchmark/external llama-server is active. GPU/RAM bars above are live; per-layer placement below reflects the app’s last known placement.
              </div>
            )}
            <div className="layer-grid">
              {layers.map((l: any) => {
                const pct = l.bytes ? Number(l.vram_bytes || 0) / Number(l.bytes) : 0;
                const onGpu = pct > 0;
                const hot = l.state === "CACHED";
                return (
                  <div key={l.layer}
                    className={`layer-cell ${onGpu ? "vram" : "ram"} ${selected === l.layer ? "selected" : ""}`}
                    onClick={() => openLayer(l.layer)}
                    title={`layer ${l.layer} · ${l.kind} · ${fmtBytes(l.bytes)} · ${fmtBytes(l.vram_bytes)} on GPU`}>
                    <div className="row" style={{ justifyContent: "space-between" }}>
                      <span className="n">{l.layer}</span>
                      <span className={`badge ${l.kind === "ssm" ? "ssm" : "attn"}`}>{l.kind === "ssm" ? "SSM" : "ATT"}</span>
                    </div>
                    <div className="row" style={{ justifyContent: "space-between" }}>
                      <span className="t">{fmtBytes(l.bytes, 0)}</span>
                      <span className="t">{pct >= 0.99 ? "GPU" : hot ? "HOT" : pct > 0 ? "MIX" : "RAM"}</span>
                    </div>
                    <div className="fill" style={{ width: `${Math.min(100, pct * 100)}%` }} />
                  </div>
                );
              })}
            </div>
            <div className="row wrap" style={{ marginTop: 12, gap: 14 }}>
              <span className="tiny faint"><span className="badge vram">GPU</span> on VRAM</span>
              <span className="tiny faint"><span className="badge ram">RAM</span> host / offloaded</span>
              <span className="tiny faint">{layers.length} layers · {fmtBytes(weightTotal)} total</span>
            </div>
          </>
        )}
      </Card>

      {detail && (
        <Card title={`Layer ${detail.layer} · ${detail.kind} · ${fmtBytes(detail.bytes)}`}
          right={<button className="btn sm ghost" onClick={() => { setSelected(null); setDetail(null); }}>Close</button>}>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Tensor</th><th>Type</th><th>Shape</th><th>Bytes</th><th>Tier</th><th>Experts</th><th>Offset</th></tr></thead>
              <tbody>
                {(detail.tensors || []).map((t: any) => (
                  <tr key={t.name}>
                    <td className="mono tiny">{t.name}</td>
                    <td>{t.type}</td>
                    <td className="mono tiny">{(t.dims || []).join(" × ")}</td>
                    <td>{fmtBytes(t.bytes)}</td>
                    <td><Pill tone={t.tier === "vram" ? "ok" : t.tier === "ram" ? "warn" : "muted"}>{t.tier}</Pill></td>
                    <td>{t.experts || ""}</td>
                    <td className="mono tiny faint">{t.offset}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
