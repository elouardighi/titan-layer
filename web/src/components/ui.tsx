import React from "react";

export function Card(props: React.PropsWithChildren<{ title?: string; right?: React.ReactNode; className?: string; tight?: boolean }>) {
  return (
    <div className={`card ${props.tight ? "tight" : ""} ${props.className || ""}`}>
      {(props.title || props.right) && (
        <div className="card-head">
          {props.title && <h3>{props.title}</h3>}
          {props.right && <div className="right">{props.right}</div>}
        </div>
      )}
      {props.children}
    </div>
  );
}

export function Stat(props: { label: string; value: React.ReactNode; sub?: React.ReactNode; accent?: string }) {
  return (
    <div className="card tight">
      <div className="label">{props.label}</div>
      <div className="kpi" style={props.accent ? { color: props.accent } : undefined}>{props.value}</div>
      {props.sub && <div className="tiny faint" style={{ marginTop: 2 }}>{props.sub}</div>}
    </div>
  );
}

export function Pill(props: { tone?: "ok" | "warn" | "bad" | "muted"; children: React.ReactNode; mono?: boolean; title?: string }) {
  return (
    <span className={`pill ${props.tone || ""} ${props.mono ? "mono" : ""}`} title={props.title}>
      <span className="dot" />
      {props.children}
    </span>
  );
}

export function Sparkline(props: { values: number[]; color?: string; max?: number; height?: number }) {
  const { values } = props;
  const h = props.height ?? 54;
  const w = 300;
  const max = props.max ?? Math.max(1, ...values);
  const pts = values.length
    ? values.map((v, i) => `${(i / Math.max(1, values.length - 1)) * w},${h - (Math.min(v, max) / max) * (h - 4) - 2}`).join(" ")
    : "";
  return (
    <svg className="spark" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none">
      <defs>
        <linearGradient id={`g${props.color || "x"}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={props.color || "#7c9cff"} stopOpacity="0.35" />
          <stop offset="100%" stopColor={props.color || "#7c9cff"} stopOpacity="0" />
        </linearGradient>
      </defs>
      {values.length > 1 && (
        <>
          <polygon points={`0,${h} ${pts} ${w},${h}`} fill={`url(#g${props.color || "x"})`} />
          <polyline points={pts} fill="none" stroke={props.color || "#7c9cff"} strokeWidth="1.6" />
        </>
      )}
    </svg>
  );
}

function escapeHtml(s: string) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function inline(s: string) {
  return escapeHtml(s)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noreferrer">$1</a>');
}

export function Markdown({ text }: { text: string }) {
  const html = React.useMemo(() => {
    const parts = text.split(/```/);
    let out = "";
    parts.forEach((part, i) => {
      if (i % 2 === 1) {
        const nl = part.indexOf("\n");
        const lang = nl > -1 ? part.slice(0, nl).trim() : part.trim();
        const code = nl > -1 ? part.slice(nl + 1) : "";
        out += `<pre><span class="lang">${escapeHtml(lang || "code")}</span><code>${escapeHtml(code)}</code></pre>`;
      } else {
        const lines = part.split("\n");
        let inList = false;
        for (const line of lines) {
          const li = /^\s*[-*]\s+(.*)$/.exec(line);
          if (li) {
            if (!inList) { out += "<ul>"; inList = true; }
            out += `<li>${inline(li[1])}</li>`;
            continue;
          }
          if (inList) { out += "</ul>"; inList = false; }
          const h = /^(#{1,4})\s+(.*)$/.exec(line);
          if (h) { out += `<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`; continue; }
          if (!line.trim()) continue;
          out += `<p>${inline(line)}</p>`;
        }
        if (inList) out += "</ul>";
      }
    });
    return out;
  }, [text]);
  return <div className="md" dangerouslySetInnerHTML={{ __html: html }} />;
}

export function Bar(props: { value: number; max: number; kind: "vram" | "ram" | "nvme" | "cpu" }) {
  const pct = Math.max(0, Math.min(100, props.max ? (props.value / props.max) * 100 : 0));
  return (
    <div className={`bar ${props.kind}`}>
      <span style={{ width: `${pct}%` }} />
    </div>
  );
}

export function KV({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <div className="kv">
      {rows.map(([k, v], i) => (
        <React.Fragment key={i}>
          <div className="k">{k}</div>
          <div className="v">{v}</div>
        </React.Fragment>
      ))}
    </div>
  );
}
