"use client";

import { useRef, useState } from "react";

type Edits = { rotY: number; scale: number; zoom: number; spin: number; bg: string };
const DEFAULT_EDITS: Edits = { rotY: 0, scale: 1, zoom: 1, spin: 1, bg: "" };

type Step = { id: string; label: string; state: "active" | "done"; detail?: string };
type DebugInfo = {
  passes: number;
  repaired: boolean;
  clean: boolean;
  remainingIssues: string[];
};

const EXAMPLES = [
  "A luxury perfume landing page with a 3D glass bottle that disassembles as I scroll.",
  "A futuristic SaaS homepage with a glowing rotating wireframe globe and telemetry overlays.",
  "A bold sneaker drop page with a 3D shoe that spins and explodes into parts on scroll.",
];

export default function Home() {
  const [prompt, setPrompt] = useState("");
  const [sentPrompt, setSentPrompt] = useState("");
  const [followup, setFollowup] = useState("");
  const [html, setHtml] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [steps, setSteps] = useState<Step[]>([]);
  const [debug, setDebug] = useState<DebugInfo | null>(null);
  const [started, setStarted] = useState(false);

  const [edits, setEdits] = useState<Edits>(DEFAULT_EDITS);
  const [showEdit, setShowEdit] = useState(false);
  const iframeRef = useRef<HTMLIFrameElement>(null);

  const [publishing, setPublishing] = useState(false);
  const [published, setPublished] = useState<{ vercelUrl?: string; githubUrl?: string } | null>(null);
  const [device, setDevice] = useState<"desktop" | "mobile">("desktop");

  function applyEdit(next: Partial<Edits>) {
    const merged = { ...edits, ...next };
    setEdits(merged);
    iframeRef.current?.contentWindow?.postMessage({ type: "forge-edit", payload: merged }, "*");
  }

  function bakedHtml(): string {
    const inject = `<script>window.__forgeBaked=${JSON.stringify(edits)};</script>`;
    if (html.includes("</body>")) return html.replace("</body>", inject + "</body>");
    return html + inject;
  }

  function upsertStep(s: Step) {
    setSteps((prev) => {
      const i = prev.findIndex((p) => p.id === s.id);
      if (i === -1) return [...prev, s];
      const copy = prev.slice();
      copy[i] = s;
      return copy;
    });
  }

  async function runPrompt(text: string) {
    if (!text.trim() || loading) return;
    setStarted(true);
    setLoading(true);
    setError("");
    setHtml("");
    setDebug(null);
    setSteps([]);
    setPublished(null);
    setEdits(DEFAULT_EDITS);
    setShowEdit(false);
    setSentPrompt(text);

    try {
      const res = await fetch("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: text }),
      });
      if (!res.body) throw new Error("No response stream.");
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        let nl: number;
        while ((nl = buf.indexOf("\n")) >= 0) {
          const line = buf.slice(0, nl).trim();
          buf = buf.slice(nl + 1);
          if (!line) continue;
          let ev: Record<string, unknown>;
          try {
            ev = JSON.parse(line);
          } catch {
            continue;
          }
          if (ev.t === "step") {
            upsertStep({ id: ev.id as string, label: ev.label as string, state: ev.state as "active" | "done", detail: ev.detail as string | undefined });
          } else if (ev.t === "result") {
            setHtml(ev.html as string);
            setDebug(ev.debug as DebugInfo);
          } else if (ev.t === "error") {
            setError(ev.error as string);
          }
        }
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }

  async function publish() {
    if (!html || publishing) return;
    setPublishing(true);
    setError("");
    setPublished(null);
    try {
      const res = await fetch("/api/publish", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ html: bakedHtml(), name: sentPrompt.slice(0, 40) }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Publish failed.");
      setPublished({ vercelUrl: data.vercelUrl, githubUrl: data.githubUrl });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Publish failed.");
    } finally {
      setPublishing(false);
    }
  }

  function download() {
    const blob = new Blob([bakedHtml()], { type: "text/html" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "falconforge-site.html";
    a.click();
    URL.revokeObjectURL(url);
  }

  function openInNewTab() {
    const blob = new Blob([bakedHtml()], { type: "text/html" });
    window.open(URL.createObjectURL(blob), "_blank");
  }

  // ============================ LANDING ============================
  if (!started) {
    return (
      <main style={{ position: "relative", height: "100vh", overflow: "hidden" }}>
        <div className="aurora" />
        <div style={{ position: "relative", zIndex: 1, height: "100%", display: "flex", flexDirection: "column" }}>
          <header style={{ display: "flex", alignItems: "center", gap: 10, padding: "18px 24px" }}>
            <span style={{ fontSize: 22 }}>🦅</span>
            <strong style={{ fontSize: 17 }}>FalconForge</strong>
            <span style={{ color: "rgba(255,255,255,0.6)", fontSize: 13 }}>prompt → live 3D website</span>
          </header>

          <div style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: 24 }}>
            <h1 style={{ fontSize: 40, fontWeight: 700, marginBottom: 28, textAlign: "center", textShadow: "0 2px 30px rgba(0,0,0,0.4)" }}>
              Got an idea? Let&apos;s forge it in 3D.
            </h1>

            <div
              style={{
                width: "min(720px, 92vw)",
                background: "rgba(18,18,26,0.8)",
                backdropFilter: "blur(12px)",
                border: "1px solid rgba(255,255,255,0.12)",
                borderRadius: 18,
                padding: 16,
                boxShadow: "0 20px 60px rgba(0,0,0,0.4)",
              }}
            >
              <textarea
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                onKeyDown={(e) => {
                  if ((e.metaKey || e.ctrlKey) && e.key === "Enter") runPrompt(prompt);
                }}
                placeholder="Describe the 3D site you want — e.g. a sneaker drop page with a shoe that explodes apart on scroll…"
                rows={3}
                style={{
                  width: "100%",
                  resize: "none",
                  background: "transparent",
                  color: "var(--text)",
                  border: "none",
                  outline: "none",
                  fontSize: 16,
                  lineHeight: 1.5,
                }}
              />
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginTop: 10 }}>
                <span style={{ color: "var(--muted)", fontSize: 13 }}>⌘↵ to forge</span>
                <button
                  onClick={() => runPrompt(prompt)}
                  disabled={!prompt.trim()}
                  style={{
                    width: 40,
                    height: 40,
                    borderRadius: 12,
                    border: "none",
                    background: prompt.trim() ? "var(--accent)" : "var(--border)",
                    color: "#fff",
                    fontSize: 18,
                    cursor: prompt.trim() ? "pointer" : "default",
                  }}
                >
                  ↑
                </button>
              </div>
            </div>

            <div style={{ display: "flex", gap: 10, marginTop: 22, flexWrap: "wrap", justifyContent: "center", maxWidth: 760 }}>
              {EXAMPLES.map((ex) => (
                <button
                  key={ex}
                  onClick={() => runPrompt(ex)}
                  style={{
                    background: "rgba(255,255,255,0.06)",
                    border: "1px solid rgba(255,255,255,0.12)",
                    color: "rgba(255,255,255,0.85)",
                    borderRadius: 999,
                    padding: "8px 14px",
                    fontSize: 12.5,
                    cursor: "pointer",
                    maxWidth: 320,
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                  }}
                >
                  {ex}
                </button>
              ))}
            </div>
          </div>
        </div>
      </main>
    );
  }

  // ============================ WORKSPACE ============================
  const activeLabel = steps.find((s) => s.state === "active")?.label;

  return (
    <main style={{ display: "flex", flexDirection: "column", height: "100vh" }}>
      {/* Top bar */}
      <header
        style={{
          display: "flex",
          alignItems: "center",
          gap: 12,
          padding: "0 16px",
          height: 52,
          borderBottom: "1px solid var(--border)",
          flex: "0 0 auto",
        }}
      >
        <button
          onClick={() => setStarted(false)}
          style={{ display: "flex", alignItems: "center", gap: 8, background: "none", border: "none", color: "var(--text)", cursor: "pointer" }}
        >
          <span style={{ fontSize: 18 }}>🦅</span>
          <strong style={{ fontSize: 15 }}>FalconForge</strong>
        </button>

        <div style={{ flex: 1, display: "flex", justifyContent: "center", alignItems: "center", gap: 8 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, background: "var(--panel)", border: "1px solid var(--border)", borderRadius: 8, padding: "5px 12px", fontSize: 13 }}>
            <span style={{ color: "var(--green)" }}>●</span> Homepage
          </div>
          <button
            onClick={() => iframeRef.current && (iframeRef.current.srcdoc = html)}
            disabled={!html}
            title="Refresh preview"
            style={{ background: "var(--panel)", border: "1px solid var(--border)", color: "var(--text)", borderRadius: 8, width: 32, height: 32, cursor: html ? "pointer" : "default" }}
          >
            ⟳
          </button>
          <div style={{ display: "flex", background: "var(--panel)", border: "1px solid var(--border)", borderRadius: 8, overflow: "hidden" }}>
            <button onClick={() => setDevice("desktop")} title="Desktop" style={{ background: device === "desktop" ? "var(--accent)" : "transparent", border: "none", color: "#fff", padding: "6px 10px", cursor: "pointer" }}>🖥</button>
            <button onClick={() => setDevice("mobile")} title="Mobile" style={{ background: device === "mobile" ? "var(--accent)" : "transparent", border: "none", color: "#fff", padding: "6px 10px", cursor: "pointer" }}>📱</button>
          </div>
        </div>

        <button onClick={download} disabled={!html} style={{ background: "var(--panel)", border: "1px solid var(--border)", color: "var(--text)", borderRadius: 8, padding: "7px 14px", fontSize: 13, cursor: html ? "pointer" : "default" }}>
          ↓ Download
        </button>
        <button
          onClick={publish}
          disabled={!html || publishing}
          style={{ background: html ? "var(--accent)" : "var(--border)", border: "none", color: "#fff", borderRadius: 8, padding: "7px 16px", fontSize: 13, fontWeight: 600, cursor: html && !publishing ? "pointer" : "default" }}
        >
          {publishing ? "Publishing…" : "🚀 Publish"}
        </button>
      </header>

      <div style={{ display: "flex", flex: 1, minHeight: 0 }}>
        {/* ---------------- Left: conversation + timeline ---------------- */}
        <section
          style={{
            width: 380,
            flex: "0 0 380px",
            borderRight: "1px solid var(--border)",
            display: "flex",
            flexDirection: "column",
            minHeight: 0,
          }}
        >
          <div style={{ flex: 1, overflowY: "auto", padding: 16, display: "flex", flexDirection: "column", gap: 14 }}>
            {/* user prompt bubble */}
            <div style={{ alignSelf: "flex-end", maxWidth: "90%", background: "var(--panel-2)", border: "1px solid var(--border)", borderRadius: "14px 14px 4px 14px", padding: "10px 14px", fontSize: 14, lineHeight: 1.5 }}>
              {sentPrompt}
            </div>

            {/* live status line */}
            {loading && activeLabel && (
              <div className="pulse" style={{ color: "var(--muted)", fontSize: 13 }}>
                {activeLabel}…
              </div>
            )}

            {/* timeline */}
            {steps.length > 0 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 10, paddingLeft: 2 }}>
                {steps.map((s) => (
                  <div key={s.id} style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
                    {s.state === "active" ? (
                      <div className="spinner" style={{ marginTop: 2 }} />
                    ) : (
                      <span style={{ color: "var(--green)", fontSize: 14, lineHeight: "18px", flex: "0 0 auto" }}>✓</span>
                    )}
                    <div style={{ fontSize: 13 }}>
                      <div style={{ color: s.state === "active" ? "var(--text)" : "var(--muted)" }}>{s.label}</div>
                      {s.detail && <div style={{ color: "var(--muted)", fontSize: 12, marginTop: 2 }}>{s.detail}</div>}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {error && (
              <div style={{ background: "#2a1620", border: "1px solid #5a2a3a", color: "#ffb3c6", borderRadius: 10, padding: 12, fontSize: 13 }}>
                {error}
              </div>
            )}

            {/* result card */}
            {html && !loading && (
              <div style={{ background: "var(--panel)", border: "1px solid var(--border)", borderRadius: 12, padding: 14, display: "flex", flexDirection: "column", gap: 10 }}>
                <div style={{ fontWeight: 600, fontSize: 14 }}>✅ Built your 3D site</div>
                {debug && (
                  <div style={{ fontSize: 12.5, color: debug.clean ? "#7ee0a8" : "#e8c46a" }}>
                    🔧 Self-debug: {debug.passes} pass{debug.passes === 1 ? "" : "es"}
                    {debug.repaired ? " (repaired)" : ""} — {debug.clean ? "clean ✓" : `${debug.remainingIssues.length} warning(s)`}
                  </div>
                )}
                {debug && !debug.clean && (
                  <ul style={{ margin: "0 0 0 16px", padding: 0, color: "#e8c46a", fontSize: 12 }}>
                    {debug.remainingIssues.map((p, i) => (
                      <li key={i}>{p}</li>
                    ))}
                  </ul>
                )}
                <div style={{ display: "flex", gap: 8 }}>
                  <button onClick={() => setShowEdit((v) => !v)} style={{ flex: 1, background: showEdit ? "var(--accent)" : "var(--panel-2)", border: "1px solid var(--border)", color: "#fff", borderRadius: 8, padding: "8px", fontSize: 13, cursor: "pointer" }}>
                    ✏️ Edit
                  </button>
                  <button onClick={publish} disabled={publishing} style={{ flex: 1, background: "#1f5a3a", border: "none", color: "#fff", borderRadius: 8, padding: "8px", fontSize: 13, fontWeight: 600, cursor: "pointer" }}>
                    🚀 Publish
                  </button>
                </div>
                {published && (
                  <div style={{ background: "#10241a", border: "1px solid #1f5a3a", borderRadius: 8, padding: 10, fontSize: 12.5 }}>
                    <div style={{ fontWeight: 600, marginBottom: 4 }}>🚀 Live!</div>
                    {published.vercelUrl && (
                      <a href={published.vercelUrl} target="_blank" rel="noreferrer" style={{ color: "#7ee0a8", wordBreak: "break-all" }}>
                        {published.vercelUrl}
                      </a>
                    )}
                    {published.githubUrl && (
                      <div>
                        <a href={published.githubUrl} target="_blank" rel="noreferrer" style={{ color: "var(--muted)" }}>
                          View on GitHub
                        </a>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* follow-up composer */}
          <div style={{ borderTop: "1px solid var(--border)", padding: 12 }}>
            <div style={{ background: "var(--panel)", border: "1px solid var(--border)", borderRadius: 12, padding: 10 }}>
              <textarea
                value={followup}
                onChange={(e) => setFollowup(e.target.value)}
                onKeyDown={(e) => {
                  if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
                    runPrompt(followup);
                    setFollowup("");
                  }
                }}
                placeholder={loading ? "Forging…" : "Describe another site to forge…"}
                rows={2}
                disabled={loading}
                style={{ width: "100%", resize: "none", background: "transparent", color: "var(--text)", border: "none", outline: "none", fontSize: 13.5 }}
              />
              <div style={{ display: "flex", justifyContent: "flex-end" }}>
                <button
                  onClick={() => {
                    runPrompt(followup);
                    setFollowup("");
                  }}
                  disabled={loading || !followup.trim()}
                  style={{ width: 32, height: 32, borderRadius: 9, border: "none", background: !loading && followup.trim() ? "var(--accent)" : "var(--border)", color: "#fff", cursor: !loading && followup.trim() ? "pointer" : "default" }}
                >
                  ↑
                </button>
              </div>
            </div>
          </div>
        </section>

        {/* ---------------- Right: preview ---------------- */}
        <section style={{ flex: 1, display: "flex", flexDirection: "column", background: "#0d0d12", minWidth: 0 }}>
          {/* browser chrome */}
          <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "8px 14px", borderBottom: "1px solid var(--border)", flex: "0 0 auto" }}>
            <div style={{ display: "flex", gap: 6 }}>
              <span style={{ width: 11, height: 11, borderRadius: 999, background: "#ff5f57", display: "inline-block" }} />
              <span style={{ width: 11, height: 11, borderRadius: 999, background: "#febc2e", display: "inline-block" }} />
              <span style={{ width: 11, height: 11, borderRadius: 999, background: "#28c840", display: "inline-block" }} />
            </div>
            <div style={{ flex: 1, background: "var(--panel)", border: "1px solid var(--border)", borderRadius: 7, padding: "4px 12px", fontSize: 12, color: "var(--muted)", textAlign: "center", maxWidth: 420, margin: "0 auto" }}>
              {html ? "falconforge.app / preview" : "about:blank"}
            </div>
            <button onClick={openInNewTab} disabled={!html} title="Open in new tab" style={{ background: "var(--panel)", border: "1px solid var(--border)", color: "var(--text)", borderRadius: 7, width: 30, height: 28, cursor: html ? "pointer" : "default" }}>
              ↗
            </button>
          </div>

          {/* preview body */}
          <div style={{ flex: 1, position: "relative", display: "flex", alignItems: "stretch", justifyContent: "center", background: "#000", minHeight: 0, padding: device === "mobile" ? 16 : 0 }}>
            {html ? (
              <>
                <iframe
                  ref={iframeRef}
                  title="preview"
                  srcDoc={html}
                  sandbox="allow-scripts"
                  style={{
                    width: device === "mobile" ? 390 : "100%",
                    height: "100%",
                    border: device === "mobile" ? "1px solid var(--border)" : "none",
                    borderRadius: device === "mobile" ? 24 : 0,
                    background: "#000",
                  }}
                />
                <button
                  onClick={() => setShowEdit((v) => !v)}
                  style={{ position: "absolute", top: 12, right: 12, background: showEdit ? "var(--accent)" : "rgba(20,20,28,0.85)", color: "#fff", border: "1px solid var(--border)", borderRadius: 8, padding: "6px 12px", fontSize: 13, cursor: "pointer", zIndex: 5 }}
                >
                  ✏️ Edit
                </button>
                {showEdit && (
                  <div style={{ position: "absolute", top: 52, right: 12, width: 240, background: "rgba(16,16,24,0.96)", border: "1px solid var(--border)", borderRadius: 12, padding: 14, zIndex: 5, display: "flex", flexDirection: "column", gap: 12 }}>
                    <div style={{ fontSize: 13, fontWeight: 600 }}>Visual edit</div>
                    {(
                      [
                        { key: "rotY", label: "Rotate Y", min: 0, max: 6.28, step: 0.01 },
                        { key: "scale", label: "Scale", min: 0.3, max: 2.5, step: 0.01 },
                        { key: "zoom", label: "Zoom", min: 0.5, max: 2.5, step: 0.01 },
                        { key: "spin", label: "Auto-spin", min: 0, max: 3, step: 0.05 },
                      ] as const
                    ).map((s) => (
                      <label key={s.key} style={{ fontSize: 12, color: "var(--muted)" }}>
                        {s.label}
                        <input type="range" min={s.min} max={s.max} step={s.step} value={edits[s.key]} onChange={(e) => applyEdit({ [s.key]: parseFloat(e.target.value) })} style={{ width: "100%" }} />
                      </label>
                    ))}
                    <label style={{ fontSize: 12, color: "var(--muted)", display: "flex", alignItems: "center", gap: 8 }}>
                      Background
                      <input type="color" value={edits.bg || "#08080c"} onChange={(e) => applyEdit({ bg: e.target.value })} style={{ width: 40, height: 24, background: "none", border: "none" }} />
                    </label>
                    <button onClick={() => applyEdit(DEFAULT_EDITS)} style={{ background: "transparent", color: "var(--accent-2)", border: "1px solid var(--border)", borderRadius: 8, padding: "6px 10px", fontSize: 12, cursor: "pointer" }}>
                      Reset
                    </button>
                    <div style={{ fontSize: 11, color: "var(--muted)" }}>Edits bake into Download &amp; Publish.</div>
                  </div>
                )}
              </>
            ) : (
              <div style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 14, color: "var(--muted)" }}>
                {loading ? (
                  <>
                    <div className="spinner" style={{ width: 26, height: 26, borderWidth: 3 }} />
                    <div className="pulse" style={{ fontSize: 14 }}>{activeLabel ? `${activeLabel}…` : "Forging your 3D site…"}</div>
                  </>
                ) : (
                  <div style={{ fontSize: 14 }}>Your live 3D site will appear here.</div>
                )}
              </div>
            )}
          </div>
        </section>
      </div>
    </main>
  );
}
