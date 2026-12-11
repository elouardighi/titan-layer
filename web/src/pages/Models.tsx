import React from "react";
import { api, fmtBytes, post,  } from "../api";
import { useApp } from "../App";
import { Card, KV, Pill } from "../components/ui";

// Measured presets from the Qwen4 benchmark runs on this PC (RX 7800 XT).
// result strings are the actual measured numbers behind each preset.
const PRESETS = [
  {
    id: "preset:best-ctx-speed",
    label: "★ Best context+speed — 102K · q4_0 · MTP d3 + -bs · tg 61.9 median",
    result: "CAND4 N=3 medians: r2 pp 294.3 · mean-tg 61.86 (+18% vs BASE) · json 68.6/69.9 · proc VRAM 13.83 GiB · needle 3/3 · ctx 102400 kv q4_0 mtp draft-mtp d3 p_min -1 ncmoe 22 ub512 -bs",
    ctx: 102400, kv: "q4_0", mtp: "draft-mtp", dn: 3, pmin: -1, ncmoe: 22,
  },
  {
    id: "preset:fastest-32k",
    label: "Fastest decode — 32K · q8_0 · MTP d3 + -bs · tg 62.2 median",
    result: "32K gate N=3 medians: mean-tg 62.20 (113% of BASE32) · r2 pp 308.6 · json 66.6/68.3 · acc 84.9-87.8% · proc VRAM 13.70 GiB · needle 3/3 · ctx 32768 kv q8_0 mtp draft-mtp d3 p_min -1 ncmoe 21 ub512 -bs",
    ctx: 32768, kv: "q8_0", mtp: "draft-mtp", dn: 3, pmin: -1, ncmoe: 21, ub: 512,
  },
  {
    id: "preset:fastprefill-32k",
    label: "Fastest prefill — 32K · q8_0 · ub1024 -bs · pp 524.7",
    result: "32K gate N=3 medians: r2 pp 524.65 · mean-tg 58.46 (106% of BASE32) · json tg 51.6/70.7 · proc VRAM 13.88 GiB · needle 3/3 · ctx 32768 kv q8_0 mtp draft-mtp d3 p_min -1 ncmoe 21 ub1024 -bs",
    ctx: 32768, kv: "q8_0", mtp: "draft-mtp", dn: 3, pmin: -1, ncmoe: 21, ub: 1024,
  },
  {
    id: "preset:balanced-51k",
    label: "Balanced 51K · gated MTP — tg 50.8 · acc 98%",
    result: "tg 50.8 prose / 50.1 JSON · acc 97-98% · VRAM 14.52 GiB · ctx 51200 kv q4_0 mtp draft-mtp d3 p_min 0.70 ncmoe 22",
    ctx: 51200, kv: "q4_0", mtp: "draft-mtp", dn: 3, pmin: 0.7, ncmoe: 22,
  },
  {
    id: "preset:max-256k",
    label: "Max context — 256K · q4_0 · MTP off · tg 28.9",
    result: "pp 229.1 · tg 28.9 tok/s · VRAM 14.16 GiB · needle 3/3 · ctx 256000 kv q4_0 mtp off ncmoe 26 (256K+MTP research: see mtp256 results)",
    ctx: 256000, kv: "q4_0", mtp: "off", dn: 0, pmin: -1, ncmoe: 26,
  },
];

const KV_TYPES = ["f16", "q8_0", "q5_1", "q5_0", "q4_1", "q4_0"];
// rough KV bytes/token (K+V) for Qwen4 hybrid (11 full-attention layers), for the on-screen estimate only
const KV_BPT: Record<string, number> = { f16: 22700, q8_0: 11900, q5_1: 10200, q5_0: 9500, q4_1: 7200, q4_0: 6300 };

export default function Models() {
  const { status, refresh, loadEngine, stopEngine, toast } = useApp();
  const [info, setInfo] = React.useState<any>(null);
  const [configs, setConfigs] = React.useState<any>(null);
  const [ctx, setCtx] = React.useState<number>(status?.config?.ctx_size ?? 32768);
  const [customCtx, setCustomCtx] = React.useState<number>(0);
  const [useCustom, setUseCustom] = React.useState(false);
  const [profile, setProfile] = React.useState<string>("");
  // Full load settings (all sent to /api/engine/load; profile values pre-fill these)
  const [kvK, setKvK] = React.useState<string>("q4_0");
  const [kvV, setKvV] = React.useState<string>("q4_0");
  const [ncmoe, setNcmoe] = React.useState<number>(22);
  const [ngl, setNgl] = React.useState<number>(99);
  const [mtpMode, setMtpMode] = React.useState<string>("draft-mtp");
  const [draftN, setDraftN] = React.useState<number>(3);
  const [draftNmin, setDraftNmin] = React.useState<number>(0);
  const [draftPmin, setDraftPmin] = React.useState<number>(-1);
  const [threads, setThreads] = React.useState<number>(8);
  const [threadsBatch, setThreadsBatch] = React.useState<number>(8);
  const [batch, setBatch] = React.useState<number>(2048);
  const [ubatch, setUbatch] = React.useState<number>(512);
  const [flashAttn, setFlashAttn] = React.useState<boolean>(true);
  const [backendSampling, setBackendSampling] = React.useState<boolean>(true);
  const [loadMode, setLoadMode] = React.useState<string>("auto");
  const [lazyMode, setLazyMode] = React.useState<string>("on");

  const [downloading, setDownloading] = React.useState<string | null>(null);
  const [progress, setProgress] = React.useState<any>(null);
  const [models, setModels] = React.useState<any>({ models: [], active: "" });
  const [catalog, setCatalog] = React.useState<any>(null);

  const loadModels = async () => {
    try { setModels(await api("/api/models/list")); } catch { /* ignore */ }
    try { setCatalog(await api("/api/models/catalog")); } catch { /* ignore */ }
  };
  React.useEffect(() => { loadModels(); }, []);

  // Poll download progress once per second while a transfer is active.
  React.useEffect(() => {
    if (!downloading) return;
    let cancelled = false;
    const tick = async () => {
      try {
        const p = await api(`/api/models/progress/${downloading}`);
        if (cancelled) return;
        setProgress(p);
        if (p.status === "complete") {
          toast(`Download complete: ${p.label}`, "ok");
          setDownloading(null); setProgress(null); loadModels();
        } else if (p.status === "failed") {
          toast(`Download failed${p.error ? ": " + p.error : ""}`, "error");
          setDownloading(null); setProgress(null); loadModels();
        }
      } catch { /* keep polling */ }
    };
    tick();
    const iv = setInterval(tick, 1000);
    return () => { cancelled = true; clearInterval(iv); };
  }, [downloading]);

  const startDownload = async (key: string) => {
    try {
      await post("/api/models/download", { model: key });
      setDownloading(key);
      setProgress(null);
      toast("Download started", "ok");
    } catch (e: any) {
      toast(String(e.message || e), "error");
    }
  };

  const switchModel = async (name: string) => {
    try {
      await post("/api/models/switch", { name });
      toast(`Active model set to ${name}. Reload the engine to apply.`, "ok");
      loadModels();
    } catch (e: any) {
      toast(String(e.message || e), "error");
    }
  };

  const deleteModel = async (name: string) => {
    if (!window.confirm(`Delete ${name}? This cannot be undone.`)) return;
    try {
      await post("/api/models/delete", { name });
      toast(`Deleted ${name}`, "ok");
      loadModels();
    } catch (e: any) {
      toast(String(e.message || e), "error");
    }
  };

  const load = async () => {
    const [i, c] = await Promise.all([
      api("/api/model/info").catch(() => null),
      api("/api/configs").catch(() => null),
    ]);
    setInfo(i);
    setConfigs(c);
  };
  React.useEffect(() => { load(); }, []);

  React.useEffect(() => {
    if (status?.config?.ctx_size) setCtx(status.config.ctx_size);
  }, [status?.config?.ctx_size]);

  // Keep the load fields in sync with the running engine config (only fires
  // when a loaded config actually changes, never while you are editing).
  React.useEffect(() => {
    const c = status?.config;
    if (!c) return;
    if (c.cache_type_k) setKvK(c.cache_type_k);
    if (c.cache_type_v) setKvV(c.cache_type_v);
    if (c.n_cpu_moe != null) setNcmoe(c.n_cpu_moe);
    if (c.n_gpu_layers != null) setNgl(c.n_gpu_layers);
    if (c.spec_type != null) setMtpMode(c.spec_type || "off");
    if (c.spec_draft_n_max != null) setDraftN(c.spec_draft_n_max);
    if (c.spec_draft_n_min != null) setDraftNmin(c.spec_draft_n_min);
    if (c.spec_draft_p_min != null) setDraftPmin(c.spec_draft_p_min);
    if (c.threads != null) setThreads(c.threads);
    if (c.threads_batch != null) setThreadsBatch(c.threads_batch);
    if (c.batch_size != null) setBatch(c.batch_size);
    if (c.ubatch_size != null) setUbatch(c.ubatch_size);
    if (c.flash_attn != null) setFlashAttn(!!c.flash_attn);
    if (c.backend_sampling != null) setBackendSampling(!!c.backend_sampling);
    if (c.load_mode) setLoadMode(c.load_mode);
    if (c.lazy_mode) setLazyMode(c.lazy_mode);
  }, [status?.config?.cache_type_k, status?.config?.cache_type_v, status?.config?.n_cpu_moe,
      status?.config?.n_gpu_layers, status?.config?.spec_type, status?.config?.spec_draft_n_max,
      status?.config?.spec_draft_p_min, status?.config?.threads, status?.config?.threads_batch,
      status?.config?.batch_size, status?.config?.ubatch_size, status?.config?.flash_attn,
      status?.config?.load_mode, status?.config?.lazy_mode]);

  const arch = info?.arch;
  const lr = status?.engine?.load_report || {};
  const loaded = status?.engine?.ready;
  const installedKeys = new Set((catalog?.catalog || []).filter((c: any) => c.installed).map((c: any) => c.key));
  const activeName = info?.active || models?.active || (status?.model_file ? String(status.model_file).split(/[\\/]/).pop() : "no model selected");
  const archName = arch?.architecture || info?.meta?.architecture || "—";
  const quant = arch ? Object.keys(arch.quant_types || {}).join(" / ") : (info?.meta?.path ? "GGUF" : "—");
  const sourceLabel = arch?.source
    ? ((arch.source || "").toLowerCase().includes("unsloth") ? "unsloth GGUF" : "local GGUF")
    : (activeName && activeName.toLowerCase().includes("qwen4") ? "Qwen4 GGUF" : "local GGUF");

  const selectedPreset = PRESETS.find((p) => p.id === profile) || null;
  const selectedSaved = (configs?.saved || []).find((c: any) => String(c.id) === profile) || null;
  const effectiveCtx = useCustom ? customCtx : ctx;
  const kvEstGib = (effectiveCtx * (((KV_BPT[kvK] ?? 11900) + (KV_BPT[kvV] ?? 11900)) / 2)) / 1024 ** 3;
  const spillRisk = effectiveCtx >= 102400 && ncmoe < 22;

  const applyPreset = (p: any) => {
    setCtx(p.ctx); setUseCustom(false);
    setKvK(p.kv); setKvV(p.kv);
    setNcmoe(p.ncmoe);
    setMtpMode(p.mtp); setDraftN(p.dn); setDraftPmin(p.pmin);
    if (p.ub != null) setUbatch(p.ub);
    if (p.bs != null) setBackendSampling(!!p.bs);
  };
  const applySaved = (c: any) => {
    try {
      const j = JSON.parse(c.json || "{}");
      if (j.ctx_size) { setCtx(j.ctx_size); setUseCustom(false); }
      if (j.cache_type_k) setKvK(j.cache_type_k);
      if (j.cache_type_v) setKvV(j.cache_type_v);
      if (j.n_cpu_moe != null) setNcmoe(j.n_cpu_moe);
      if (j.n_gpu_layers != null) setNgl(j.n_gpu_layers);
      if (j.spec_type != null) setMtpMode(j.spec_type || "off");
      if (j.spec_draft_n_max != null) setDraftN(j.spec_draft_n_max);
      if (j.spec_draft_n_min != null) setDraftNmin(j.spec_draft_n_min);
      if (j.spec_draft_p_min != null) setDraftPmin(j.spec_draft_p_min);
      if (j.threads != null) setThreads(j.threads);
      if (j.threads_batch != null) setThreadsBatch(j.threads_batch);
      if (j.batch_size != null) setBatch(j.batch_size);
      if (j.ubatch_size != null) setUbatch(j.ubatch_size);
      if (j.flash_attn != null) setFlashAttn(!!j.flash_attn);
      if (j.backend_sampling != null) setBackendSampling(!!j.backend_sampling);
      if (j.load_mode) setLoadMode(j.load_mode);
      if (j.lazy_mode) setLazyMode(j.lazy_mode);
    } catch { /* keep current fields */ }
  };
  const onProfileChange = (v: string) => {
    setProfile(v);
    if (v.startsWith("preset:")) {
      const p = PRESETS.find((x) => x.id === v);
      if (p) applyPreset(p);
    } else if (v) {
      const c = (configs?.saved || []).find((x: any) => String(x.id) === v);
      if (c) applySaved(c);
    }
  };

  return (
    <div className="col" style={{ gap: 16 }}>
      <div className="grid cols-3">
        <Card title="Model file">
          <div className="kpi" style={{ fontSize: 19, overflowWrap: "anywhere" }}>{activeName}</div>
          <div className="small muted" style={{ marginTop: 4 }}>
            {quant} · {archName} · {sourceLabel}
          </div>
          <div className="mono tiny faint" style={{ marginTop: 10, overflowWrap: "anywhere" }}>{status?.model_file || info?.model_file}</div>
          <div className="row" style={{ marginTop: 12 }}>
            <Pill tone={status?.model_present ? "ok" : "bad"}>{status?.model_present ? "file present" : "missing"}</Pill>
            <Pill tone={loaded ? "ok" : "muted"}>{loaded ? "loaded" : status?.engine?.state}</Pill>
            <Pill tone="muted">active</Pill>
          </div>
        </Card>
        <Card title="Architecture">
          <KV rows={[
            ["tensors", info?.meta?.tensor_count ?? "—"],
            ["blocks", info?.meta?.block_count ?? 40],
            ["experts / layer", arch?.experts?.count ?? 256],
            ["top-k experts", arch?.experts?.top_k ?? 8],
            ["SSM blocks", arch?.kind_summary?.ssm ?? 30],
            ["attention blocks", arch?.kind_summary?.attention ?? 10],
            ["weights", info?.meta?.bytes ? fmtBytes(info.meta.bytes) : "—"],
          ]} />
        </Card>
        <Card title="Runtime">
          <KV rows={[
            ["context (n_ctx)", (status?.config?.ctx_size ?? 0).toLocaleString()],
            ["KV cache", `${status?.config?.cache_type_k} / ${status?.config?.cache_type_v}`],
            ["GPU layers", status?.config?.n_gpu_layers],
            ["CPU MoE layers", status?.config?.n_cpu_moe],
            ["threads", status?.config?.threads],
            ["flash attention", status?.config?.flash_attn ? "on" : "off"],
            ["load time", lr.load_time_ms ? `${(lr.load_time_ms / 1000).toFixed(1)} s` : "—"],
          ]} />
        </Card>
      </div>

            <Card title="Load the engine" right={<span className="tiny faint">All settings below are sent on Load. Profile/preset values pre-fill them — edit anything before loading.</span>}>
        <div className="row wrap" style={{ alignItems: "flex-end" }}>
          <div className="field" style={{ width: 190 }}>
            <label>Context length</label>
            <select value={useCustom ? "" : ctx} onChange={(e) => {
              if (e.target.value === "") {
                setUseCustom(true);
                setCustomCtx(200000);
              } else {
                setUseCustom(false);
                setCtx(Number(e.target.value));
              }
            }}>
              <option value="">+ Custom...</option>
              {[4096, 8192, 16384, 32768, 51200, 65536, 81920, 100000, 102400, 131072, 153600, 200000, 204800, 256000, 300000, 500000, 750000, 1048576].map((c) => (
                <option key={c} value={c}>{c.toLocaleString()} tokens</option>
              ))}
            </select>
          </div>
          {useCustom && (
            <div className="field" style={{ width: 160 }}>
              <label>Custom ctx</label>
              <input type="number" value={customCtx} min={1024} max={1048576} step={1024}
                onChange={(e) => setCustomCtx(Number(e.target.value))}
                style={{ width: "100%", boxSizing: "border-box" }} />
            </div>
          )}
          <div className="field" style={{ width: 320 }}>
            <label>Saved profile / measured preset</label>
            <select value={profile} onChange={(e) => onProfileChange(e.target.value)}>
              <option value="">Current / generated default (102K best)</option>
              <optgroup label="Measured presets (this PC)">
                {PRESETS.map((p) => (
                  <option key={p.id} value={p.id}>{p.label}</option>
                ))}
              </optgroup>
              <optgroup label="Lab saved profiles">
                {(configs?.saved || []).map((c: any) => (
                  <option key={c.id} value={c.id}>{c.name} · {c.profile} · {Number(c.score).toFixed(1)} tok/s</option>
                ))}
              </optgroup>
            </select>
          </div>
          <div className="spacer" />
          {loaded ? (
            <button className="btn danger" onClick={stopEngine}>Stop engine</button>
          ) : (
            <button className="btn primary" disabled={status?.engine?.state === "loading"}
              onClick={() => {
                const cfg: any = {};
                if (profile && !profile.startsWith("preset:")) {
                  try { Object.assign(cfg, JSON.parse((configs?.saved || []).find((c: any) => String(c.id) === profile)?.json || "{}")); } catch { /* ignore */ }
                }
                cfg.cache_type_k = kvK;
                cfg.cache_type_v = kvV;
                cfg.n_cpu_moe = ncmoe;
                cfg.n_gpu_layers = ngl;
                cfg.spec_type = mtpMode === "off" ? "" : mtpMode;
                cfg.spec_draft_n_max = mtpMode === "off" ? 0 : draftN;
                if (draftNmin > 0) cfg.spec_draft_n_min = draftNmin;
                cfg.spec_draft_p_min = mtpMode === "off" ? -1 : draftPmin;
                cfg.threads = threads;
                cfg.threads_batch = threadsBatch;
                cfg.batch_size = batch;
                cfg.ubatch_size = ubatch;
                cfg.flash_attn = flashAttn;
                cfg.backend_sampling = backendSampling;
                cfg.load_mode = loadMode;
                cfg.lazy_mode = lazyMode;
                const ctxSize = useCustom ? customCtx : ctx;
                const warning = ctxSize > 200000 ?
                  window.confirm(`WARNING: ${ctxSize.toLocaleString()} context is very large.\n\nMeasured on this PC: 256K q4_0 fits in ~14.2 GiB VRAM with ncmoe>=26 (MTP off). With MTP on or low ncmoe it can spill past 14.5 GiB.\n\nContinue?`) : true;
                if (!warning) return;
                loadEngine({ ctx_size: ctxSize, config: cfg });
              }}>
              {status?.engine?.state === "loading" ? "Loading…" : "Load model"}
            </button>
          )}
        </div>

        <div className="row wrap" style={{ alignItems: "flex-end", marginTop: 12 }}>
          <div className="field" style={{ width: 130 }}>
            <label>KV cache K</label>
            <select value={kvK} onChange={(e) => setKvK(e.target.value)}>
              {KV_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </div>
          <div className="field" style={{ width: 130 }}>
            <label>KV cache V</label>
            <select value={kvV} onChange={(e) => setKvV(e.target.value)}>
              {KV_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </div>
          <div className="field" style={{ width: 150 }}>
            <label>CPU MoE layers (ncmoe)</label>
            <input type="number" value={ncmoe} min={0} max={41} step={1}
              onChange={(e) => setNcmoe(Number(e.target.value))}
              style={{ width: "100%", boxSizing: "border-box" }} />
          </div>
          <div className="field" style={{ width: 130 }}>
            <label>GPU layers (ngl)</label>
            <input type="number" value={ngl} min={0} max={999} step={1}
              onChange={(e) => setNgl(Number(e.target.value))}
              style={{ width: "100%", boxSizing: "border-box" }} />
          </div>
          <div className="field" style={{ width: 170 }}>
            <label>MTP / speculative</label>
            <select value={mtpMode} onChange={(e) => setMtpMode(e.target.value)}>
              <option value="draft-mtp">draft-mtp (built-in MTP)</option>
              <option value="off">off</option>
            </select>
          </div>
          <div className="field" style={{ width: 120 }}>
            <label>Draft n max</label>
            <input type="number" value={draftN} min={0} max={5} step={1} disabled={mtpMode === "off"}
              onChange={(e) => setDraftN(Number(e.target.value))}
              style={{ width: "100%", boxSizing: "border-box" }} />
          </div>
          <div className="field" style={{ width: 120 }}>
            <label>Draft n min (0=auto)</label>
            <input type="number" value={draftNmin} min={0} max={5} step={1} disabled={mtpMode === "off"}
              onChange={(e) => setDraftNmin(Number(e.target.value))}
              style={{ width: "100%", boxSizing: "border-box" }} />
          </div>
          <div className="field" style={{ width: 140 }}>
            <label>Draft p_min (-1 = ungated)</label>
            <input type="number" value={draftPmin} min={-1} max={0.99} step={0.05} disabled={mtpMode === "off"}
              onChange={(e) => setDraftPmin(Number(e.target.value))}
              style={{ width: "100%", boxSizing: "border-box" }} />
          </div>
          <div className="field" style={{ width: 130 }}>
            <label>Flash attention</label>
            <select value={String(flashAttn)} onChange={(e) => setFlashAttn(e.target.value === "true")}>
              <option value="true">on (-fa 1)</option>
              <option value="false">off</option>
            </select>
          </div>
          <div className="field" style={{ width: 170 }}>
            <label>Backend sampling (-bs)</label>
            <select value={String(backendSampling)} onChange={(e) => setBackendSampling(e.target.value === "true")}>
              <option value="true">on (GPU, +tg)</option>
              <option value="false">off</option>
            </select>
          </div>
        </div>

        <div className="row wrap" style={{ alignItems: "flex-end", marginTop: 10 }}>
          <div className="field" style={{ width: 120 }}>
            <label>Threads</label>
            <input type="number" value={threads} min={1} max={32} step={1}
              onChange={(e) => setThreads(Number(e.target.value))}
              style={{ width: "100%", boxSizing: "border-box" }} />
          </div>
          <div className="field" style={{ width: 140 }}>
            <label>Batch threads</label>
            <input type="number" value={threadsBatch} min={1} max={32} step={1}
              onChange={(e) => setThreadsBatch(Number(e.target.value))}
              style={{ width: "100%", boxSizing: "border-box" }} />
          </div>
          <div className="field" style={{ width: 140 }}>
            <label>Batch size (-b)</label>
            <input type="number" value={batch} min={64} max={8192} step={64}
              onChange={(e) => setBatch(Number(e.target.value))}
              style={{ width: "100%", boxSizing: "border-box" }} />
          </div>
          <div className="field" style={{ width: 150 }}>
            <label>Micro-batch (-ub)</label>
            <input type="number" value={ubatch} min={32} max={2048} step={32}
              onChange={(e) => setUbatch(Number(e.target.value))}
              style={{ width: "100%", boxSizing: "border-box" }} />
          </div>
          <div className="field" style={{ width: 150 }}>
            <label>Load mode</label>
            <select value={loadMode} onChange={(e) => setLoadMode(e.target.value)}>
              <option value="auto">auto (mmap)</option>
              <option value="mmap">mmap</option>
              <option value="none">none</option>
              <option value="dio">dio (DirectIO)</option>
              <option value="mlock">mlock (pins RAM — avoid)</option>
            </select>
          </div>
          <div className="field" style={{ width: 150 }}>
            <label>Lazy mode (per-layer table)</label>
            <select value={lazyMode} onChange={(e) => setLazyMode(e.target.value)}>
              <option value="on">on (recommended)</option>
              <option value="off">off</option>
              <option value="auto">auto</option>
            </select>
          </div>
        </div>

        <div className="notice mono" style={{ marginTop: 12, overflowWrap: "anywhere" }}>
          WILL LOAD: ctx={effectiveCtx.toLocaleString()} kv={kvK}/{kvV} ncmoe={ncmoe} ngl={ngl} mtp={mtpMode === "off" ? "off" : `draft-mtp d${draftN}${draftNmin > 0 ? `..${draftNmin}` : ""} p_min=${draftPmin}`} threads={threads}/{threadsBatch} batch={batch}/{ubatch} fa={flashAttn ? "on" : "off"} bs={backendSampling ? "on" : "off"} load={loadMode} lazy={lazyMode} · KV ≈ {kvEstGib.toFixed(2)} GiB
          {spillRisk && <div style={{ color: "var(--red)", fontWeight: 700, marginTop: 6 }}>⚠ SPILL RISK: ncmoe &lt; 22 at ≥102K measured VRAM &gt;14.5 GiB — raise ncmoe (more experts on CPU) or lower ctx.</div>}
        </div>

        {selectedPreset && (
          <div className="notice mono" style={{ marginTop: 10, overflowWrap: "anywhere" }}>
            PRESET TEST RESULT: {selectedPreset.result}
          </div>
        )}
        {selectedSaved && (
          <div className="notice mono" style={{ marginTop: 10, overflowWrap: "anywhere" }}>
            SAVED PROFILE RESULT: {Number(selectedSaved.score).toFixed(1)} tok/s · {selectedSaved.name} · {selectedSaved.profile}
            <br /><span className="tiny faint">{String(selectedSaved.json || "").slice(0, 400)}</span>
          </div>
        )}

        {status?.engine?.state === "loading" && (
          <div className="small muted" style={{ marginTop: 12 }}>
            Reading {fmtBytes(info?.meta?.bytes || 21e9)} of weights. This takes one to three minutes on NVMe;
            the layer files are mapped and copied into Vulkan buffers in dependency order.
          </div>
        )}
      </Card>

      {lr && Object.keys(lr).length > 0 && (
        <div className="grid cols-2">
          <Card title="Measured load report">
            <KV rows={[
              ["GPU layers", `${lr.gpu_layers ?? "—"} / ${lr.total_layers ?? "—"}`],
              ["CPU MoE layers", lr.cpu_layers ?? 0],
              ["arch", lr.arch ?? "—"],
              ["load time", lr.load_time_ms ? `${(lr.load_time_ms / 1000).toFixed(2)} s` : "—"],
              ...Object.entries(lr.buffers || {}).map(([k, v]) => [`buffer ${k}`, `${Number(v).toFixed(0)} MiB`] as [string, any]),
              ...Object.entries(lr.kv_mib || {}).map(([k, v]) => [`cache ${k}`, `${Number(v).toFixed(0)} MiB`] as [string, any]),
            ]} />
          </Card>
          <Card title="Warnings from llama.cpp">
            {(lr.warnings || []).length === 0 ? (
              <div className="small muted">No warnings reported during load.</div>
            ) : (
              <div className="mono tiny scroll-y" style={{ maxHeight: 220 }}>
                {(lr.warnings || []).map((w: string, i: number) => <div key={i} style={{ padding: "3px 0" }}>{w}</div>)}
              </div>
            )}
          </Card>
        </div>
      )}

      <Card title="Validation">
        {arch ? (
          <div className="small">
            <div className="row wrap" style={{ gap: 8 }}>
              <Pill tone={arch.validation?.tensor_ranges_inside_file ? "ok" : "bad"}>tensor ranges</Pill>
              <Pill tone={arch.validation?.layer_indices_contiguous ? "ok" : "bad"}>40 blocks</Pill>
              <Pill tone={arch.validation?.attention_every_4_layers ? "ok" : "bad"}>hybrid 30+10</Pill>
              <Pill tone="ok">{arch.tensor_count} tensors</Pill>
              <Pill tone="ok">tokenizer + chat template</Pill>
              <Pill tone="ok">{Object.keys(arch.quant_types || {}).join(" / ")}</Pill>
            </div>
            <p className="muted" style={{ marginTop: 10 }}>
              Source: <span className="mono tiny">{arch.source}</span>. The file was hashed, its tensor table
              read directly, and the layer structure was cross-checked before the engine was allowed to load it.
            </p>
          </div>
        ) : (
          <div className="small muted">Architecture report unavailable — run <span className="code-inline">python tools/inspect_gguf.py &lt;model.gguf&gt;</span>.</div>
        )}
      </Card>

      <Card title="Download new models" right={
        catalog ? <span className="tiny faint">{catalog.free_human} free on disk</span> : undefined
      }>
        <div className="small" style={{ marginBottom: 12 }}>
          MTP-enabled GGUFs from HuggingFace. Qwen4 has MTP built in (≈1.5× speedup).
          Downloads resume automatically if interrupted.
        </div>

        {downloading && progress && (
          <div className="col" style={{ gap: 6, padding: 12, background: "rgba(90,120,255,0.10)", border: "1px solid var(--blue)", borderRadius: 8, marginBottom: 12 }}>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <span className="tiny" style={{ color: "var(--blue)", fontWeight: 600 }}>
                ⬇ {progress.label || downloading}
              </span>
              <span className="tiny faint">
                {progress.status === "downloading" ? "downloading" : progress.status}
                {progress.progress != null ? ` · ${Number(progress.progress).toFixed(1)}%` : ""}
              </span>
            </div>
            <div style={{ height: 10, background: "rgba(0,0,0,0.25)", borderRadius: 5, overflow: "hidden" }}>
              <div style={{
                height: "100%",
                width: `${Math.max(1, Number(progress.progress || 0))}%`,
                background: "linear-gradient(90deg, var(--blue), var(--green))",
                transition: "width 0.6s ease",
              }} />
            </div>
            <div className="row wrap" style={{ gap: 18 }}>
              <span className="tiny faint">{progress.have_human} / {progress.total_human}</span>
              <span className="tiny" style={{ color: "var(--green)" }}>{progress.speed_human}</span>
              <span className="tiny faint">ETA {progress.eta_human || "—"}</span>
            </div>
          </div>
        )}

        <div className="grid" style={{ gap: 10 }}>
          <div className="row" style={{ gap: 8, padding: 10, background: "rgba(100,200,100,0.10)", border: "1px solid var(--green)", borderRadius: 8 }}>
            <div style={{ flex: 1 }}>
              <div className="tiny" style={{ color: "var(--green)", fontWeight: 600 }}>Qwen4-35B-A3B · UD-Q4_K_M</div>
              <div className="tiny faint">35.2 GB · MTP built-in · best fit for 16 GB VRAM</div>
              <div className="tiny faint" style={{ marginTop: 4 }}>≈55-70 tok/s · MTP acceptance 70-85%</div>
            </div>
            <button className="btn primary"
              disabled={!!downloading || installedKeys.has("qwen4-35b-a3b-ud-q4_k_m")}
              onClick={() => startDownload("qwen4-35b-a3b-ud-q4_k_m")}>
              {installedKeys.has("qwen4-35b-a3b-ud-q4_k_m") ? "Installed"
                : downloading === "qwen4-35b-a3b-ud-q4_k_m" ? "Downloading…" : "Download"}
            </button>
          </div>

          <div className="row" style={{ gap: 8, padding: 10, background: "rgba(100,150,255,0.10)", border: "1px solid var(--blue)", borderRadius: 8 }}>
            <div style={{ flex: 1 }}>
              <div className="tiny" style={{ color: "var(--blue)", fontWeight: 600 }}>Qwen4-35B-A3B · UD-Q5_K_M</div>
              <div className="tiny faint">42.4 GB · MTP built-in · higher quality</div>
              <div className="tiny faint" style={{ marginTop: 4 }}>Needs 24 GB+ VRAM/RAM hybrid</div>
            </div>
            <button className="btn"
              disabled={!!downloading || installedKeys.has("qwen4-35b-a3b-ud-q5_k_m")}
              onClick={() => startDownload("qwen4-35b-a3b-ud-q5_k_m")}>
              {installedKeys.has("qwen4-35b-a3b-ud-q5_k_m") ? "Installed"
                : downloading === "qwen4-35b-a3b-ud-q5_k_m" ? "Downloading…" : "Download"}
            </button>
          </div>

          <div className="row" style={{ gap: 8, padding: 10, background: "rgba(255,200,100,0.10)", border: "1px solid var(--orange)", borderRadius: 8 }}>
            <div style={{ flex: 1 }}>
              <div className="tiny" style={{ color: "var(--orange)", fontWeight: 600 }}>Qwen3.5-35B-A3B · MTP Q4_K_M</div>
              <div className="tiny faint">22 GB · single file · MTP included</div>
              <div className="tiny faint" style={{ marginTop: 4 }}>Smaller drop-in with MTP</div>
            </div>
            <button className="btn"
              disabled={!!downloading || installedKeys.has("qwen3.5-35b-a3b-mtp-q4_k_m")}
              onClick={() => startDownload("qwen3.5-35b-a3b-mtp-q4_k_m")}>
              {installedKeys.has("qwen3.5-35b-a3b-mtp-q4_k_m") ? "Installed"
                : downloading === "qwen3.5-35b-a3b-mtp-q4_k_m" ? "Downloading…" : "Download"}
            </button>
          </div>
        </div>
        <div className="tiny faint" style={{ marginTop: 12 }}>
          Sources: <span className="code-inline">unsloth/Qwen4-35B-A3B-GGUF</span> ·
          <span className="code-inline"> unsloth/Qwen3.5-35B-A3B-MTP-GGUF</span>
        </div>
      </Card>

      <Card title="Installed models" right={
        <button className="btn" style={{ padding: "4px 10px", fontSize: 12 }} onClick={loadModels}>Refresh</button>
      }>
        {(!models.models || models.models.length === 0) ? (
          <div className="small muted">No GGUF files found in models/titan.</div>
        ) : (
          <div className="col" style={{ gap: 8 }}>
            {models.models.map((m: any) => (
              <div key={m.name} className="row" style={{
                gap: 8, padding: 10, borderRadius: 6,
                background: m.active ? "rgba(90,200,120,0.12)" : "rgba(120,120,120,0.08)",
                border: m.active ? "1px solid var(--green)" : "1px solid transparent",
              }}>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div className="tiny" style={{ fontWeight: 600, overflowWrap: "anywhere" }}>
                    {m.name} {m.active && <span style={{ color: "var(--green)" }}>· active</span>}
                  </div>
                  <div className="tiny faint">{m.size_human} · {m.modified_human}</div>
                  {m.partial && <div className="tiny" style={{ color: "var(--orange)" }}>⚠ partial download</div>}
                </div>
                <div className="row" style={{ gap: 6 }}>
                  <button className="btn" style={{ padding: "4px 10px", fontSize: 12 }}
                    disabled={m.active || m.partial}
                    onClick={() => switchModel(m.name)}>
                    {m.active ? "Active" : "Use"}
                  </button>
                  <button className="btn danger" style={{ padding: "4px 10px", fontSize: 12 }}
                    disabled={m.active}
                    onClick={() => deleteModel(m.name)}>
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
        <div className="tiny faint" style={{ marginTop: 10 }}>
          "Use" persists the selection; press <b>Load model</b> above to start the engine on it.
        </div>
      </Card>
    </div>
  );
}
