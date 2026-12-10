import React from "react";
import { api } from "../api";
import { Card, Pill } from "../components/ui";

export default function Logs() {
  const [lines, setLines] = React.useState<string[]>([]);
  const [events, setEvents] = React.useState<any[]>([]);
  const [follow, setFollow] = React.useState(true);
  const boxRef = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    const load = async () => {
      try {
        const [l, e] = await Promise.all([api("/api/logs?lines=400"), api("/api/events?limit=200")]);
        setLines(l.lines || []);
        setEvents(e.events || []);
      } catch { /* ignore */ }
    };
    load();
    const id = setInterval(load, 2000);
    return () => clearInterval(id);
  }, []);

  React.useEffect(() => {
    if (follow && boxRef.current) boxRef.current.scrollTop = boxRef.current.scrollHeight;
  }, [lines, follow]);

  return (
    <div className="col" style={{ gap: 16 }}>
      <Card title="llama-server output" right={
        <span className="row" style={{ gap: 10 }}>
          <span className={`switch ${follow ? "on" : ""}`} onClick={() => setFollow((f) => !f)}>
            <span className="track"><span className="thumb" /></span>
            <span className="tiny">follow</span>
          </span>
          <button className="btn sm ghost" onClick={() => navigator.clipboard.writeText(lines.join("\n"))}>Copy</button>
        </span>
      }>
        <div ref={boxRef} className="mono tiny scroll-y"
          style={{ background: "#08090c", border: "1px solid var(--border)", borderRadius: 10, padding: 12, height: 420 }}>
          {lines.length === 0 ? <span className="faint">No engine log yet — load the model.</span> :
            lines.map((l, i) => (
              <div key={i} style={{ whiteSpace: "pre-wrap", color: /error|fail|abort/i.test(l) ? "var(--red)" : /warn/i.test(l) ? "var(--amber)" : "var(--text-dim)" }}>
                {l}
              </div>
            ))}
        </div>
      </Card>

      <Card title="System events" right={<Pill tone="muted">{events.length}</Pill>}>
        <div className="table-wrap" style={{ maxHeight: 300 }}>
          <table>
            <thead><tr><th>time</th><th>level</th><th>source</th><th>message</th></tr></thead>
            <tbody>
              {events.map((e) => (
                <tr key={e.id}>
                  <td className="mono tiny faint">{new Date(e.ts * 1000).toLocaleTimeString()}</td>
                  <td><span className={`badge ${e.level === "error" ? "" : ""}`} style={{ color: e.level === "error" ? "var(--red)" : "var(--text-dim)" }}>{e.level}</span></td>
                  <td className="tiny">{e.source}</td>
                  <td className="tiny">{e.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
