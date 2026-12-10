import React from "react";
import { fmtNum } from "../api";
import { useApp } from "../App";
import { Card, Markdown, Pill } from "../components/ui";

type Msg = {
  role: "system" | "user" | "assistant";
  content: string;
  reasoning?: string;
  stats?: { tokens: number; seconds: number; tps: number; ttft?: number };
};

const DEFAULT_SYSTEM =
  "You are TITAN, a precise local assistant running on the user's own machine. Answer directly, use Markdown when it helps, and never invent benchmark numbers.";

export default function Chat() {
  const { status, loadEngine, toast } = useApp();
  const [messages, setMessages] = React.useState<Msg[]>([]);
  const [input, setInput] = React.useState("");
  const [streaming, setStreaming] = React.useState(false);
  const [liveTps, setLiveTps] = React.useState<number | null>(null);
  const [maxTokens, setMaxTokens] = React.useState(512);
  const [temperature, setTemperature] = React.useState(0.7);
  const [thinking, setThinking] = React.useState(false);
  const [system, setSystem] = React.useState(DEFAULT_SYSTEM);
  const abortRef = React.useRef<AbortController | null>(null);
  const scrollRef = React.useRef<HTMLDivElement>(null);
  const ready = !!status?.engine?.ready;
  const ctxSize = status?.config?.ctx_size ?? 0;
  const usedTokens = messages.reduce((a, m) => a + Math.ceil(m.content.length / 3.6), 0);

  React.useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, streaming]);

  async function send(regenerate = false) {
    if (streaming) return;
    if (!ready) { toast("Load the model first", "error"); return; }
    let history = messages;
    if (regenerate) {
      const lastUser = [...messages].reverse().find((m) => m.role === "user");
      if (!lastUser) return;
      history = messages.slice(0, messages.lastIndexOf(lastUser));
      setMessages(history);
    } else {
      if (!input.trim()) return;
      const userMsg: Msg = { role: "user", content: input.trim() };
      history = [...messages, userMsg];
      setMessages(history);
      setInput("");
    }

    const modelName = (status?.model_file || "titan-local").split(/[\\/]/).pop() || "titan-local";
    const payload = {
      model: modelName,
      messages: [{ role: "system", content: system }, ...history.map((m) => ({ role: m.role, content: m.content }))],
      stream: true,
      max_tokens: maxTokens,
      temperature,
      top_p: 0.95,
      chat_template_kwargs: { enable_thinking: thinking },
    };

    const ac = new AbortController();
    abortRef.current = ac;
    setStreaming(true);
    setLiveTps(null);
    const t0 = performance.now();
    let acc = "";
    let reason = "";
    let firstTokenAt = 0;
    let tokenCount = 0;
    setMessages((m) => [...m, { role: "assistant", content: "" }]);

    try {
      const res = await fetch("/v1/chat/completions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: ac.signal,
      });
      if (!res.ok || !res.body) {
        const txt = await res.text();
        throw new Error(txt || `HTTP ${res.status}`);
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      let timings: any = null;
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const lines = buf.split("\n");
        buf = lines.pop() || "";
        for (const line of lines) {
          const l = line.trim();
          if (!l.startsWith("data:")) continue;
          const data = l.slice(5).trim();
          if (data === "[DONE]") continue;
          try {
            const obj = JSON.parse(data);
            const rc = obj.choices?.[0]?.delta?.reasoning_content ?? "";
            const delta = obj.choices?.[0]?.delta?.content ?? "";
            if (obj.timings) timings = obj.timings;
            if (obj.usage?.completion_tokens) tokenCount = obj.usage.completion_tokens;
            if (rc) {
              reason += rc;
              setMessages((m) => {
                const copy = [...m];
                copy[copy.length - 1] = { ...copy[copy.length - 1], reasoning: reason };
                return copy;
              });
            }
            if (delta) {
              if (!firstTokenAt) firstTokenAt = performance.now();
              acc += delta;
              tokenCount += delta.split(/\s+/).filter(Boolean).length > 0 ? 1 : 0;
              const elapsed = (performance.now() - t0) / 1000;
              setLiveTps(acc.length > 0 ? (acc.split(" ").length / Math.max(0.001, elapsed - (firstTokenAt - t0) / 1000)) : null);
              setMessages((m) => {
                const copy = [...m];
                copy[copy.length - 1] = { role: "assistant", content: acc };
                return copy;
              });
            }
          } catch {
            /* partial json */
          }
        }
      }
      const seconds = (performance.now() - t0) / 1000;
      const tps = timings?.predicted_per_second ?? (tokenCount && seconds ? tokenCount / seconds : 0);
      setLiveTps(null);
      setMessages((m) => {
        const copy = [...m];
        copy[copy.length - 1] = {
          role: "assistant",
          content: acc || "(empty response)",
          reasoning: reason || undefined,
          stats: {
            tokens: timings?.predicted_n ?? tokenCount,
            seconds,
            tps,
            ttft: timings?.prompt_ms,
          },
        };
        return copy;
      });
    } catch (e: any) {
      if (e.name === "AbortError") {
        setMessages((m) => {
          const copy = [...m];
          const last = copy[copy.length - 1];
          if (last && last.role === "assistant") last.content = last.content || "(stopped)";
          return copy;
        });
      } else {
        toast(String(e.message || e), "error");
        setMessages((m) => m.slice(0, -1));
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  }

  const stop = () => {
    abortRef.current?.abort();
  };

  return (
    <div className="chat-layout" style={{ height: "100%" }}>
      <div className="chat-scroll" ref={scrollRef}>
        {!ready && (
          <Card>
            <div className="row wrap">
              <div>
                <h3 style={{ fontSize: 15, marginBottom: 4 }}>The model is not loaded</h3>
                <p className="muted small">
                  Load the active model into the engine. Weights live on the NVMe drive and are
                  placed across the RX 7800 XT and system RAM by TITAN BRAIN.
                </p>
              </div>
              <div className="spacer" />
              <button className="btn primary" onClick={() => loadEngine()} disabled={status?.engine?.state === "loading"}>
                {status?.engine?.state === "loading" ? "Loading model…" : "Load model"}
              </button>
            </div>
          </Card>
        )}

        {messages.length === 0 && ready && (
          <div className="empty">
            <div style={{ fontSize: 34, marginBottom: 10 }}>◈</div>
            <div style={{ color: "var(--text)", fontWeight: 600, marginBottom: 4 }}>TITAN LAYER is ready</div>
            <div className="small">Context window: {ctxSize.toLocaleString()} tokens · {status?.config?.cache_type_k} KV cache</div>
            <div className="row" style={{ justifyContent: "center", marginTop: 16, flexWrap: "wrap" }}>
              {[
                "Explain the difference between SSM state and KV cache.",
                "Write a Rust function that parses GGUF headers.",
                "Draft a benchmark plan for a 21 GB model on 16 GB VRAM.",
              ].map((s) => (
                <button key={s} className="btn sm" onClick={() => setInput(s)}>{s}</button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role} fade-in`}>
            <div className="avatar">{m.role === "user" ? "YOU" : "TL"}</div>
            <div className="body">
              <div className="meta">
                <strong style={{ color: "var(--text-dim)" }}>{m.role === "user" ? "You" : "TITAN"}</strong>
                {m.stats && (
                  <>
                    <span>{m.stats.tokens} tokens</span>
                    <span>{m.stats.tps.toFixed(1)} tok/s</span>
                    <span>{m.stats.seconds.toFixed(1)} s</span>
                    {m.stats.ttft ? <span>prefill {Math.round(m.stats.ttft)} ms</span> : null}
                  </>
                )}
                <div className="spacer" />
                {m.content && (
                  <button className="icon-btn" title="Copy" onClick={() => { navigator.clipboard.writeText(m.content); toast("Copied"); }}>⧉</button>
                )}
              </div>
              <div className="bubble">
                {m.role === "assistant" && m.reasoning && (
                  <details style={{ marginBottom: 8 }}>
                    <summary className="tiny faint">reasoning</summary>
                    <pre className="tiny" style={{ whiteSpace: "pre-wrap", color: "var(--text-faint)", margin: "6px 0 0" }}>{m.reasoning}</pre>
                  </details>
                )}
                {m.role === "assistant" ? <Markdown text={m.content || "…"} /> : <div style={{ whiteSpace: "pre-wrap" }}>{m.content}</div>}
              </div>
              {i === messages.length - 1 && m.role === "assistant" && !streaming && (
                <div className="row" style={{ marginTop: 6 }}>
                  <button className="btn sm ghost" onClick={() => send(true)}>Regenerate</button>
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      <div>
        <div className="row" style={{ marginBottom: 8, gap: 12, flexWrap: "wrap" }}>
          <span className="pill mono" title="Approximate context use">
            ctx ≈ {fmtNum(usedTokens, 0)} / {ctxSize.toLocaleString()}
          </span>
          {liveTps ? <Pill mono tone="ok">{liveTps.toFixed(1)} tok/s live</Pill> : null}
          {streaming ? <span className="pill warn"><span className="dot" />generating</span> : null}
          <div className="spacer" />
          <label className="row tiny faint" style={{ gap: 6 }}>
            max tokens
            <input type="number" style={{ width: 84 }} value={maxTokens} min={16} max={8192}
              onChange={(e) => setMaxTokens(Number(e.target.value))} />
          </label>
          <label className="row tiny faint" style={{ gap: 6 }}>
            temp
            <input type="number" style={{ width: 70 }} step={0.1} value={temperature} min={0} max={2}
              onChange={(e) => setTemperature(Number(e.target.value))} />
          </label>
          <span className={`switch ${thinking ? "on" : ""}`} onClick={() => setThinking((t) => !t)}
            title="Enable the model's reasoning block (slower, more tokens)">
            <span className="track"><span className="thumb" /></span>
            <span className="tiny">reasoning</span>
          </span>
        </div>
        <div className="composer">
          <textarea
            rows={2}
            placeholder={ready ? "Message TITAN LAYER…  (Enter to send, Shift+Enter for newline)" : "Load the model to start chatting"}
            value={input}
            disabled={streaming}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
            }}
          />
          {streaming ? (
            <button className="btn danger" onClick={stop}>Stop</button>
          ) : (
            <button className="btn primary" onClick={() => send()} disabled={!ready || !input.trim()}>Send</button>
          )}
        </div>
        <div className="row tiny faint" style={{ marginTop: 6, justifyContent: "space-between" }}>
          <span>Inference runs locally on the RX 7800 XT via Vulkan.</span>
          <button className="btn sm ghost" onClick={() => { setMessages([]); setLiveTps(null); }}>Clear conversation</button>
        </div>
      </div>
    </div>
  );
}
