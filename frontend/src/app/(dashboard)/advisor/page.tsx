"use client";

import { useState, useRef, useEffect } from "react";
import { useScenarios } from "@/lib/hooks/use-scenarios";
import { advisor } from "@/lib/api/endpoints";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Brain, Send, Loader2, AlertCircle, Bot, User } from "lucide-react";

interface Message {
  role: "user" | "assistant" | "system";
  content: string;
}

export default function AdvisorPage() {
  const { data: scenariosList } = useScenarios();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [advisorAvailable, setAdvisorAvailable] = useState<boolean | null>(
    null
  );
  const messagesEndRef = useRef<HTMLDivElement>(null);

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
    if (!selectedId) return;
    setLoading(true);
    setMessages((prev) => [
      ...prev,
      { role: "system", content: "Analyzing your retirement scenario..." },
    ]);
    try {
      const { data } = await advisor.analyze(selectedId);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `**Analysis:**\n\n${data.analysis}\n\n**Risk Level:** ${data.risk_level}\n\n**Recommendations:**\n${data.recommendations.map((r: string) => `- ${r}`).join("\n")}`,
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

  const handleSend = async () => {
    if (!input.trim() || !selectedId) return;
    const question = input.trim();
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: question }]);
    setLoading(true);

    try {
      const { data } = await advisor.question(selectedId, question);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: data.answer },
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
  };

  return (
    <div className="flex h-[calc(100vh-3rem)] flex-col space-y-4">
      <div>
        <h1 className="text-3xl font-bold">AI Retirement Advisor</h1>
        <p className="text-muted-foreground">
          Get personalized retirement advice powered by AI
        </p>
      </div>

      {advisorAvailable === false && (
        <Card className="border-yellow-500/30 bg-yellow-500/5">
          <CardContent className="flex items-center gap-3 p-4">
            <AlertCircle className="h-5 w-5 text-yellow-500" />
            <p className="text-sm">
              AI Advisor service is not available. Make sure Ollama is running
              and configured in docker-compose.
            </p>
          </CardContent>
        </Card>
      )}

      {/* Scenario Selector */}
      <Card className="shrink-0">
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Active Scenario</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-2">
            {scenariosList?.map((s) => (
              <button
                key={s.id}
                onClick={() => {
                  setSelectedId(s.id);
                  setMessages([]);
                }}
                className={`rounded-full border px-3 py-1 text-sm transition-colors ${
                  selectedId === s.id
                    ? "border-primary bg-primary/10 text-primary"
                    : "border-border hover:border-primary/50"
                }`}
              >
                {s.name}
              </button>
            ))}
          </div>
          {selectedId && (
            <Button
              variant="outline"
              size="sm"
              className="mt-3"
              onClick={handleAnalyze}
              disabled={loading}
            >
              <Brain className="mr-1 h-3 w-3" />
              Analyze Scenario
            </Button>
          )}
        </CardContent>
      </Card>

      {/* Chat Messages */}
      <Card className="flex-1 overflow-hidden">
        <CardContent className="flex h-full flex-col p-0">
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {messages.length === 0 && (
              <div className="flex h-full flex-col items-center justify-center text-center text-muted-foreground">
                <Brain className="mb-4 h-12 w-12" />
                <p className="text-lg font-medium">
                  Select a scenario and ask a question
                </p>
                <p className="mt-1 text-sm">
                  Try: &quot;What is my biggest risk?&quot; or &quot;Should I
                  delay Social Security?&quot;
                </p>
              </div>
            )}
            {messages.map((msg, i) => (
              <div
                key={i}
                className={`flex gap-3 ${
                  msg.role === "user" ? "justify-end" : "justify-start"
                }`}
              >
                {msg.role !== "user" && (
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/10">
                    <Bot className="h-4 w-4 text-primary" />
                  </div>
                )}
                <div
                  className={`max-w-[80%] rounded-lg px-4 py-2 text-sm ${
                    msg.role === "user"
                      ? "bg-primary text-primary-foreground"
                      : msg.role === "system"
                      ? "bg-muted text-muted-foreground italic"
                      : "bg-card border"
                  }`}
                >
                  <p className="whitespace-pre-wrap">{msg.content}</p>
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

          {/* Input */}
          <div className="border-t p-4">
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
                placeholder={
                  selectedId
                    ? "Ask about your retirement plan..."
                    : "Select a scenario first"
                }
                disabled={!selectedId || loading}
              />
              <Button
                type="submit"
                size="icon"
                disabled={!selectedId || !input.trim() || loading}
              >
                <Send className="h-4 w-4" />
              </Button>
            </form>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
