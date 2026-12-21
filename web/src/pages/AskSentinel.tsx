import { FormEvent, useEffect, useRef, useState } from "react";
import { API_URL } from "../api";
import { useApp } from "../context/AppContext";

const SUGGESTIONS = [
  "Should I irrigate my maize today?",
  "What is the rain risk in the next 3 hours?",
  "Is it safe to spray pesticides now?",
  "What is the current heat stress level?",
  "Je, ninaweza kumwagilia mazao leo?",
  "Give me a summary of today's conditions.",
];

interface EvidenceItem {
  endpoint: string;
  timestamp_utc?: string;
  data_source?: string;
  values?: Record<string, any>;
}

interface Message {
  role: "user" | "assistant";
  text: string;
  response_type?: "llm" | "agent" | "templated" | "refusal";
  templated?: boolean;
  grounded?: boolean;
  grounding_fallback?: boolean;
  language_fallback?: boolean;
  ungrounded_numbers?: string[];
  evidence?: EvidenceItem[];
  loading?: boolean;
}

function Dots() {
  return (
    <span style={{ display: "inline-flex", gap: 5, padding: "6px 2px" }}>
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          style={{
            width: 6,
            height: 6,
            borderRadius: "50%",
            background: "#86868b",
            display: "inline-block",
            animation: `blink 1.2s ${i * 0.2}s ease-in-out infinite`,
          }}
        />
      ))}
      <style>{`@keyframes blink { 0%,100%{opacity:.2} 50%{opacity:1} }`}</style>
    </span>
  );
}

export function AskSentinel() {
  const { state } = useApp();
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showConfig, setShowConfig] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Clear any legacy client-side API key saved by older builds.
    localStorage.removeItem("sentinel_api_key");
    localStorage.removeItem("sentinel_provider");
  }, []);

  async function send(q: string) {
    if (!q.trim() || loading) return;
    setError(null);
    setMessages((m) => [...m, { role: "user", text: q }]);
    setQuestion("");
    setLoading(true);
    setMessages((m) => [...m, { role: "assistant", text: "", loading: true }]);

    try {
      const reqBody: Record<string, any> = { question: q };
      if (state.isSimulated) {
        reqBody.simulation_context = {
          simulated: true,
          scenario: state.simulatedScenario,
          observations: state.observations,
          rain_risk: state.rainRisk,
          irrigation: state.irrigation,
          advisories: state.advisories,
        };
      }
      const response = await fetch(`${API_URL}/assistant`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(reqBody),
      });
      if (!response.ok) {
        throw new Error(`Server error: ${response.status}`);
      }
      const body = await response.json();
      setMessages((m) => [
        ...m.filter((msg) => !msg.loading),
        {
          role: "assistant",
          text: body.answer,
          response_type: body.response_type,
          templated: body.response_type === "templated",
          grounded: body.grounded,
          grounding_fallback: body.grounding_fallback,
          language_fallback: body.language_fallback,
          ungrounded_numbers: body.ungrounded_numbers || [],
          evidence: body.evidence || [],
        },
      ]);
    } catch (err: any) {
      setMessages((m) => m.filter((msg) => !msg.loading));
      setError(err?.message || "Connection failed. Check backend is running.");
    } finally {
      setLoading(false);
      setTimeout(() => bottomRef.current?.scrollIntoView({ behavior: "smooth" }), 100);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    send(question);
  }

  return (
    <div style={{ maxWidth: 840, margin: "0 auto", paddingBottom: 64 }}>
      {/* Page header */}
      <div className="page-header" style={{ marginBottom: 28, display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 16 }}>
        <div>
          <span className="apple-badge badge-blue" style={{ marginBottom: 8 }}>
            GROUNDED AGRI-ASSISTANT
          </span>
          <h1 className="apple-title" style={{ margin: "4px 0 0 0" }}>
            Ask Sentinel
          </h1>
          <p style={{ fontSize: 14, color: "#6e6e73", marginTop: 6, fontWeight: 400 }}>
            Real-time agronomic answers grounded in verified Conduit station telemetry. English & Kiswahili supported.
          </p>
        </div>

        <button
          onClick={() => setShowConfig(!showConfig)}
          className="apple-btn apple-btn-secondary"
          aria-expanded={showConfig}
          style={{ fontSize: 12, height: 36, padding: "0 14px", marginTop: 4 }}
        >
          {showConfig ? "Hide Engine Info" : "Engine & Privacy Info"}
        </button>
      </div>

      {/* Server-side AI Engine Notice */}
      {showConfig && (
        <div className="apple-card" style={{ padding: "20px 24px", marginBottom: 28 }}>
          <p className="apple-subhead" style={{ marginBottom: 8 }}>Server-Side Engine Configuration</p>
          <p style={{ fontSize: 13, color: "#515154", margin: 0, lineHeight: 1.5 }}>
            For security, browser-supplied API keys are disabled and never stored in localStorage. Cloud LLM keys (<code>GROQ_API_KEY</code> or <code>GEMINI_API_KEY</code>) are read strictly from server environment variables. With no keys configured, Sentinel runs its deterministic offline rule-based engine using tool outputs only.
          </p>
        </div>
      )}

      {/* Suggestions */}
      {messages.length === 0 && (
        <div className="apple-card" style={{ padding: "24px", marginBottom: 28 }}>
          <p className="apple-subhead" style={{ marginBottom: 12 }}>Suggested Farmer Queries</p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {SUGGESTIONS.map((s) => (
              <button
                key={s}
                onClick={() => send(s)}
                disabled={loading}
                style={{
                  background: "rgba(0, 0, 0, 0.03)",
                  border: "1px solid rgba(0, 0, 0, 0.08)",
                  borderRadius: 8,
                  padding: "8px 14px",
                  fontSize: 12,
                  fontWeight: 600,
                  color: "#1d1d1f",
                  cursor: "pointer",
                  transition: "all 0.15s ease",
                  textAlign: "left",
                }}
                onMouseEnter={(e) => {
                  (e.currentTarget as HTMLElement).style.background = "#ffffff";
                  (e.currentTarget as HTMLElement).style.borderColor = "rgba(0, 113, 227, 0.4)";
                }}
                onMouseLeave={(e) => {
                  (e.currentTarget as HTMLElement).style.background = "rgba(0, 0, 0, 0.03)";
                  (e.currentTarget as HTMLElement).style.borderColor = "rgba(0, 0, 0, 0.08)";
                }}
              >
                {s}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Error */}
      {error && (
        <div
          style={{
            background: "rgba(255, 59, 48, 0.08)",
            border: "1px solid rgba(255, 59, 48, 0.2)",
            borderRadius: 10,
            padding: "14px 18px",
            marginBottom: 20,
            fontSize: 13,
            fontWeight: 600,
            color: "#d70015",
          }}
        >
          {error}
        </div>
      )}

      {/* Messages */}
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          gap: 14,
          minHeight: messages.length > 0 ? 200 : 0,
          marginBottom: 24,
        }}
      >
        {messages.map((msg, i) => (
          <div
            key={i}
            style={{
              display: "flex",
              justifyContent: msg.role === "user" ? "flex-end" : "flex-start",
              gap: 10,
            }}
          >
            {msg.role === "assistant" && (
              <div
                style={{
                  width: 32,
                  height: 32,
                  borderRadius: 8,
                  background: "#1d1d1f",
                  color: "#ffffff",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: 11,
                  fontWeight: 800,
                  letterSpacing: "0.04em",
                  flexShrink: 0,
                  marginTop: 2,
                }}
              >
                AI
              </div>
            )}
            <div
              className={msg.role === "user" ? "chat-bubble-user" : "chat-bubble-assistant"}
              style={{
                maxWidth: "80%",
                padding: "14px 18px",
              }}
            >
              {msg.response_type === "agent" && (
                <p
                  style={{
                    fontSize: 10,
                    fontWeight: 700,
                    textTransform: "uppercase",
                    letterSpacing: "0.06em",
                    color: "#248a3d",
                    background: "rgba(52, 199, 89, 0.12)",
                    border: "1px solid rgba(52, 199, 89, 0.25)",
                    padding: "2px 8px",
                    borderRadius: 4,
                    display: "inline-block",
                    marginBottom: 8,
                  }}
                >
                  Sentinel Agro-Engine · Telemetry Grounded
                </p>
              )}
              {msg.evidence?.some((ev) => ev.data_source?.toLowerCase().includes("simulation")) && (
                <p
                  style={{
                    fontSize: 10,
                    fontWeight: 700,
                    textTransform: "uppercase",
                    letterSpacing: "0.06em",
                    color: "#92400e",
                    background: "rgba(255, 159, 10, 0.16)",
                    border: "1px solid rgba(255, 159, 10, 0.35)",
                    padding: "2px 8px",
                    borderRadius: 4,
                    display: "inline-block",
                    marginBottom: 8,
                    marginLeft: 6,
                  }}
                >
                  Simulated scenario
                </p>
              )}
              {msg.response_type === "llm" && (
                <p
                  style={{
                    fontSize: 10,
                    fontWeight: 700,
                    textTransform: "uppercase",
                    letterSpacing: "0.06em",
                    color: "#0071e3",
                    background: "rgba(0, 113, 227, 0.12)",
                    border: "1px solid rgba(0, 113, 227, 0.25)",
                    padding: "2px 8px",
                    borderRadius: 4,
                    display: "inline-block",
                    marginBottom: 8,
                  }}
                >
                  Cloud AI · Telemetry Grounded
                </p>
              )}
              {msg.templated && (
                <p
                  style={{
                    fontSize: 10,
                    fontWeight: 700,
                    textTransform: "uppercase",
                    letterSpacing: "0.06em",
                    color: "#b25e02",
                    background: "rgba(255, 159, 10, 0.12)",
                    border: "1px solid rgba(255, 159, 10, 0.25)",
                    padding: "2px 6px",
                    borderRadius: 4,
                    display: "inline-block",
                    marginBottom: 8,
                  }}
                >
                  System Template Output
                </p>
              )}
              {msg.response_type === "refusal" && (
                <p
                  style={{
                    fontSize: 10,
                    fontWeight: 700,
                    textTransform: "uppercase",
                    letterSpacing: "0.06em",
                    color: "#6e6e73",
                    background: "rgba(0, 0, 0, 0.06)",
                    border: "1px solid rgba(0, 0, 0, 0.14)",
                    padding: "2px 8px",
                    borderRadius: 4,
                    display: "inline-block",
                    marginBottom: 8,
                  }}
                >
                  Out of Scope · Refused
                </p>
              )}
              {msg.grounding_fallback && (
                <p
                  style={{
                    fontSize: 10,
                    fontWeight: 700,
                    textTransform: "uppercase",
                    letterSpacing: "0.06em",
                    color: "#b25e02",
                    background: "rgba(255, 159, 10, 0.12)",
                    border: "1px solid rgba(255, 159, 10, 0.25)",
                    padding: "2px 8px",
                    borderRadius: 4,
                    display: "inline-block",
                    marginBottom: 8,
                    marginLeft: 6,
                  }}
                >
                  Grounding Guard Triggered ({msg.ungrounded_numbers?.join(", ")})
                </p>
              )}
              {msg.loading ? (
                <Dots />
              ) : (
                <>
                  <pre
                    style={{
                      fontFamily: "inherit",
                      fontSize: 14,
                      lineHeight: 1.55,
                      color: msg.role === "user" ? "#ffffff" : "#1d1d1f",
                      fontWeight: 400,
                      whiteSpace: "pre-wrap",
                      margin: 0,
                    }}
                  >
                    {msg.text}
                  </pre>
                  {msg.role === "assistant" && msg.evidence && msg.evidence.length > 0 && (
                    <details
                      style={{
                        marginTop: 10,
                        paddingTop: 8,
                        borderTop: "1px solid rgba(0, 0, 0, 0.08)",
                        fontSize: 11,
                        color: "#515154",
                      }}
                    >
                      <summary style={{ cursor: "pointer", fontWeight: 600, color: "#005bb5" }}>
                        Why this advice (tool evidence)
                      </summary>
                      <ul style={{ margin: "6px 0 0 0", paddingLeft: 16, lineHeight: 1.5 }}>
                        {msg.evidence.map((ev, idx) => (
                          <li key={idx}>
                            <strong>{ev.endpoint}</strong>
                            {ev.data_source ? ` [${ev.data_source}]` : ""}
                            {ev.values ? `: ${JSON.stringify(ev.values)}` : ""}
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </>
              )}
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <form onSubmit={onSubmit} style={{ display: "flex", gap: 10, alignItems: "center" }}>
        <input
          className="input"
          aria-label="Ask Sentinel a farming or weather question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about current conditions, rain risk, irrigation, or Swahili advice…"
          disabled={loading}
          style={{ flex: 1, height: 44, fontSize: 14 }}
        />
        <button
          type="submit"
          className="apple-btn apple-btn-primary"
          disabled={loading || !question.trim()}
          style={{ height: 44, padding: "0 22px", fontSize: 13 }}
        >
          {loading ? "Thinking…" : "Send"}
        </button>
      </form>

      {messages.length > 0 && (
        <button
          style={{
            marginTop: 14,
            background: "transparent",
            border: "none",
            color: "#86868b",
            fontSize: 12,
            fontWeight: 500,
            cursor: "pointer",
            padding: 0,
          }}
          onClick={() => { setMessages([]); setError(null); }}
        >
          Clear conversation
        </button>
      )}
    </div>
  );
}
