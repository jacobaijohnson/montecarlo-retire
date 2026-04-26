"use client";

import { useParams, useRouter } from "next/navigation";
import { useState, useRef, useEffect, useCallback } from "react";
import { useScenario } from "@/lib/hooks/use-scenarios";
import { advisor } from "@/lib/api/endpoints";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent } from "@/components/ui/card";
import { AdvisorDisclaimerModal } from "@/components/advisor/AdvisorDisclaimerModal";
import {
  Brain,
  Send,
  Loader2,
  AlertCircle,
  Bot,
  User,
  ExternalLink,
} from "lucide-react";
import Link from "next/link";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
interface MessageMeta {
  model?: string;
  tokens?: number;
  latency_ms?: number;
}

interface Message {
  role: "user" | "assistant" | "system";
  content: string;
  meta?: MessageMeta;
}

const EXAMPLE_PROMPTS = [
  "What is my biggest risk?",
  "Should I delay Social Security?",
  "How does inflation affect my plan?",
  "What withdrawal rate is sustainable?",
];

// ---------------------------------------------------------------------------
// Citation rendering helpers
// ---------------------------------------------------------------------------
// Matches [sim:87%] or [scenario:balance@95] etc.
const CITATION_RE = /\[(sim|scenario):([^\]]+)\]/g;

function renderWithCitations(
  content: string,
  scenarioId: string,
  router: ReturnType<typeof useRouter>
) {
  const parts: React.ReactNode[] = [];
  let last = 0;
  let match: RegExpExecArray | null;
  CITATION_RE.lastIndex = 0;

  while ((match = CITATION_RE.exec(content)) !== null) {
    const [full, type, value] = match;
    if (match.index > last) {
      parts.push(content.slice(last, match.index));
    }

    const href =
      type === "scenario"
        ? `/scenarios/${scenarioId}/overview`
        : `/scenarios/${scenarioId}/simulate`;

    parts.push(
      <Link
        key={match.index}
        href={href}
        className="inline-flex items-center gap-0.5 rounded border border-primary/30 bg-primary/10 px-1.5 py-0.5 text-xs font-medium text-primary hover:bg-primary/20 transition-colors"
        title={`View in simulation: ${value}`}
      >
        {full}
        <ExternalLink className="h-3 w-3" />
      </Link>
    );
    last = match.index + full.length;
  }

  if (last < content.length) {
    parts.push(content.slice(last));
  }

  return parts.length > 0 ? parts : [content];
}

const hasCitations = (content: string) => CITATION_RE.test(content);

// ---------------------------------------------------------------------------
// Per-scenario localStorage conversation key
// ---------------------------------------------------------------------------
function conversationKey(scenarioId: string) {
  return `advisor:${scenarioId}`;
}

function loadConversation(scenarioId: string): Message[] {
  try {
    const raw = localStorage.getItem(conversationKey(scenarioId));
    return raw ? (JSON.parse(raw) as Message[]) : [];
  } catch {
    return [];
  }
}

function saveConversation(scenarioId: string, messages: Message[]) {
  try {
    localStorage.setItem(conversationKey(scenarioId), JSON.stringify(messages));
  } catch {
    // quota exceeded — ignore
  }
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------
export default function ScenarioAdvisorPage() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;
  const { data: scenario } = useScenario(id);

  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [advisorAvailable, setAdvisorAvailable] = useState<boolean | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Load persisted conversation on mount / scenario change
  useEffect(() => {
    if (id) {
      setMessages(loadConversation(id));
    }
  }, [id]);

  // Persist conversation whenever it changes
  useEffect(() => {
    if (id && messages.length > 0) {
      saveConversation(id, messages);
    }
  }, [id, messages]);

  useEffect(() => {
    advisor
      .status()
      .then(({ data }) => setAdvisorAvailable(data.available))
      .catch(() => setAdvisorAvailable(false));
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleAnalyze = async () => {
    setLoading(true);
    const startMs = Date.now();
    setMessages((prev) => [
      ...prev,
      { role: "system", content: "Analyzing your retirement scenario..." },
    ]);
    try {
      const { data } = await advisor.analyze(id);
      const latency_ms = Date.now() - startMs;
      // TODO(backend): include model/tokens in AnalysisResponse shape
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `**Analysis:**\n\n${data.analysis}\n\n**Risk Level:** ${data.risk_level}\n\n**Recommendations:**\n${data.recommendations.map((r: string) => `- ${r}`).join("\n")}`,
          meta: { latency_ms },
        },
      ]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: "system",
          content:
            "Failed to analyze scenario. Make sure the AI advisor service is running.",
        },
      ]);
    }
    setLoading(false);
  };

  const handleSend = useCallback(
    async (question?: string) => {
      const q = (question ?? input).trim();
      if (!q) return;
      setInput("");
      setMessages((prev) => [...prev, { role: "user", content: q }]);
      setLoading(true);
      const startMs = Date.now();
      try {
        const { data } = await advisor.question(id, q);
        const latency_ms = Date.now() - startMs;
        // TODO(backend): include model_name and tokens in QuestionResponse shape
        setMessages((prev) => [
          ...prev,
          {
            role: "assistant",
            content: data.answer,
            meta: { latency_ms },
          },
        ]);
      } catch {
        setMessages((prev) => [
          ...prev,
          {
            role: "system",
            content: "Failed to get a response. Please try again.",
          },
        ]);
      }
      setLoading(false);
    },
    [id, input]
  );

  return (
    <>
      <AdvisorDisclaimerModal />

      <div className="flex h-[calc(100vh-10rem)] flex-col space-y-4">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold">AI Retirement Advisor</h1>
            <p className="text-muted-foreground text-sm">
              {scenario?.name ?? "Loading..."}
            </p>
          </div>
          <Button variant="outline" onClick={handleAnalyze} disabled={loading}>
            <Brain className="mr-2 h-4 w-4" />
            Analyze Scenario
          </Button>
        </div>

        {/* Persistent compliance disclaimer — always visible, never dismissible */}
        <div className="rounded-lg border border-muted bg-muted/30 px-4 py-2.5">
          <p className="text-xs text-muted-foreground">
            <span className="font-medium">Compliance notice:</span> AI Advisor
            uses a language model. Responses may be inaccurate. Not financial,
            tax, or legal advice.
          </p>
        </div>

        {advisorAvailable === false && (
          <div className="flex items-center gap-3 rounded-lg border border-yellow-500/30 bg-yellow-500/5 p-4">
            <AlertCircle className="h-5 w-5 text-yellow-500 shrink-0" />
            <p className="text-sm">
              AI Advisor is not available. Make sure Ollama is running and
              configured in docker-compose.
            </p>
          </div>
        )}

        {/* Chat */}
        <Card className="flex-1 overflow-hidden">
          <CardContent className="flex h-full flex-col p-0">
            <div className="flex-1 overflow-y-auto p-4 space-y-4">
              {messages.length === 0 && (
                <div className="flex h-full flex-col items-center justify-center text-center text-muted-foreground">
                  <Brain className="mb-4 h-12 w-12" />
                  <p className="text-lg font-medium">
                    Ask about your retirement plan
                  </p>
                  <p className="mt-1 mb-4 text-sm">
                    Try one of these to get started:
                  </p>
                  {/* Clickable example-prompt chips */}
                  <div className="flex flex-wrap justify-center gap-2">
                    {EXAMPLE_PROMPTS.map((prompt) => (
                      <button
                        key={prompt}
                        onClick={() => handleSend(prompt)}
                        disabled={loading}
                        className="rounded-full border border-border bg-background px-3 py-1.5 text-sm hover:bg-muted/60 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        {prompt}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {messages.map((msg, i) => (
                <div
                  key={i}
                  className={`flex gap-3 ${msg.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  {msg.role !== "user" && (
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/10">
                      <Bot className="h-4 w-4 text-primary" />
                    </div>
                  )}
                  <div className="max-w-[80%] flex flex-col gap-1">
                    <div
                      className={`rounded-lg px-4 py-2 text-sm ${
                        msg.role === "user"
                          ? "bg-primary text-primary-foreground"
                          : msg.role === "system"
                            ? "bg-muted text-muted-foreground italic"
                            : "bg-card border"
                      }`}
                    >
                      {msg.role === "assistant" ? (
                        <>
                          <p className="whitespace-pre-wrap">
                            {renderWithCitations(msg.content, id, router)}
                          </p>
                          {/* No-citation disclaimer */}
                          {!hasCitations(msg.content) && (
                            <p className="mt-2 text-xs text-muted-foreground border-t pt-2">
                              Numbers above are the AI&apos;s interpretation
                              &mdash;{" "}
                              <Link
                                href={`/scenarios/${id}/simulate`}
                                className="underline underline-offset-2 hover:text-foreground"
                              >
                                verify in your Simulation results
                              </Link>
                            </p>
                          )}
                        </>
                      ) : (
                        <p className="whitespace-pre-wrap">{msg.content}</p>
                      )}
                    </div>

                    {/* Model provenance footer per assistant message */}
                    {msg.role === "assistant" && msg.meta && (
                      <p className="px-1 text-[11px] text-muted-foreground">
                        Generated by{" "}
                        <span className="font-medium">
                          {msg.meta.model ?? "AI model"}
                        </span>
                        {msg.meta.tokens != null &&
                          ` • ${msg.meta.tokens} tokens`}
                        {msg.meta.latency_ms != null &&
                          ` • ${msg.meta.latency_ms}ms`}
                      </p>
                    )}
                  </div>
                  {msg.role === "user" && (
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-secondary">
                      <User className="h-4 w-4" />
                    </div>
                  )}
                </div>
              ))}

              {loading && (
                <div className="flex items-center gap-2 text-muted-foreground">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span className="text-sm">Thinking...</span>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* Input area */}
            <div className="border-t p-4 space-y-2">
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleSend();
                }}
                className="flex gap-2"
              >
                <Input
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder="Ask about your retirement plan..."
                  disabled={loading}
                />
                <Button
                  type="submit"
                  size="icon"
                  disabled={!input.trim() || loading}
                >
                  <Send className="h-4 w-4" />
                </Button>
              </form>
              {/* Persistent page-level footer */}
              <p className="text-center text-[11px] text-muted-foreground">
                AI may make mistakes. Check important info.
              </p>
            </div>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
