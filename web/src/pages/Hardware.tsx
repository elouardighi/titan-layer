import React from "react";
import { api, fmtBytes,  } from "../api";
import { useApp } from "../App";
import { Card, KV, Pill, Stat } from "../components/ui";

export default function Hardware() {
  const { tele, status } = useApp();
  const [hw, setHw] = React.useState<any>(null);
  React.useEffect(() => {
    api("/api/hardware").then(setHw).catch(() => null);
  }, []);
  const ram = hw?.ram;
  const disk = hw?.disk;
  const cpu = hw?.cpu;
  const gpu = hw?.vulkan?.[0];

  return (
    <div className="col" style={{ gap: 16 }}>
      <div className="grid cols-3">
        <Card title="GPU">
          <div className="kpi" style={{ fontSize: 18 }}>{gpu?.name || "AMD Radeon RX 7800 XT"}</div>
          <div className="small muted" style={{ marginTop: 4 }}>Vulkan · {gpu?.id || "Vulkan0"}</div>
          <KV rows={[
            ["VRAM reported", gpu ? `${gpu.vram_total_mib} MiB` : "—"],
            ["VRAM free at probe", gpu ? `${gpu.vram_free_mib} MiB` : "—"],
            ["dedicated now", fmtBytes(tele?.vram_dedicated_bytes)],
            ["engine process", fmtBytes(tele?.vram_process_bytes)],
            ["utilization", `${tele?.gpu_util_percent?.toFixed(1) ?? "—"} %`],
          ]} />
        </Card>
        <Card title="CPU / RAM">
          <div className="kpi" style={{ fontSize: 18 }}>{cpu?.model || "Ryzen 7 8700F"}</div>
          <div className="small muted" style={{ marginTop: 4 }}>{cpu?.physical_cores} cores · {cpu?.logical_processors} threads</div>
          <KV rows={[
            ["physical RAM", fmtBytes(ram?.total_bytes)],
            ["available", fmtBytes(ram?.available_bytes)],
            ["used", fmtBytes(tele?.ram_used_bytes)],
            ["cpu load", `${tele?.cpu_percent?.toFixed(0) ?? 0} %`],
          ]} />
        </Card>
        <Card title="Storage">
          <div className="kpi" style={{ fontSize: 18 }}>{hw?.nvme?.[0]?.FriendlyName || "NVMe SSD"}</div>
          <div className="small muted" style={{ marginTop: 4 }}>{hw?.nvme?.[0]?.BusType} · {hw?.nvme?.[0]?.MediaType}</div>
          <KV rows={[
            ["volume", `${disk?.drive || "C:"} · ${fmtBytes(disk?.total_bytes)}`],
            ["free", fmtBytes(disk?.free_bytes)],
            ["read now", `${((tele?.disk_read_bps || 0) / 1e6).toFixed(1)} MB/s`],
            ["write now", `${((tele?.disk_write_bps || 0) / 1e6).toFixed(1)} MB/s`],
            ["queue", tele?.disk_queue?.toFixed(3) ?? "—"],
          ]} />
        </Card>
      </div>

      <div className="grid cols-4">
        <Stat label="GPU utilization" value={`${tele?.gpu_util_percent?.toFixed(1) ?? 0}%`} sub="sum of engine counters" />
        <Stat label="CPU load" value={`${tele?.cpu_percent?.toFixed(0) ?? 0}%`} sub="system wide" />
        <Stat label="RAM free" value={fmtBytes(tele?.ram_available_bytes)} sub={`of ${fmtBytes(tele?.ram_total_bytes)}`} />
        <Stat label="NVMe read" value={`${((tele?.disk_read_bps || 0) / 1e6).toFixed(1)} MB/s`} sub="instantaneous" />
      </div>

      <Card title="Telemetry sources" right={<Pill tone="ok">live</Pill>}>
        <div className="grid cols-2">
          <KV rows={[
            ["GPU memory", "PDH \\GPU Adapter Memory(*)\\Dedicated Usage"],
            ["GPU process", "PDH \\GPU Process Memory(*)\\Dedicated Usage"],
            ["GPU engine", "PDH \\GPU Engine(*)\\Utilization Percentage"],
            ["disk", "PDH \\LogicalDisk(C:)\\Disk Read Bytes/sec"],
            ["RAM", "GlobalMemoryStatusEx"],
            ["Vulkan", "llama.cpp --list-devices"],
          ]} />
          <div>
            <div className="label" style={{ marginBottom: 8 }}>counter status</div>
            <div className="row wrap" style={{ gap: 6 }}>
              {Object.entries(hw?.telemetry?.counters || {}).map(([k, v]) => (
                <Pill key={k} tone={v === "ok" ? "ok" : "bad"} mono>{k}: {String(v)}</Pill>
              ))}
            </div>
            <p className="small muted" style={{ marginTop: 12 }}>
              Values come from Windows performance counters for this machine. Advertised NVMe sequential
              bandwidth is never used as a proxy for random tensor reads — TITAN measures the real thing.
            </p>
          </div>
        </div>
      </Card>

      <Card title="Environment">
        <KV rows={[
          ["model file", status?.model_file],
          ["llama.cpp build", "b13016 (ggml-org) · Vulkan + CPU"],
          ["gateway", "FastAPI · http://127.0.0.1:1234"],
          ["uptime", `${status?.uptime_s ?? 0} s`],
        ]} />
      </Card>
    </div>
  );
}
