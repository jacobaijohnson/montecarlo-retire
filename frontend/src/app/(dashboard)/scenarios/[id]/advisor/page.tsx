"use client";

import { useParams } from "next/navigation";
import { useState, useRef, useEffect } from "react";
import { useScenario } from "@/lib/hooks/use-scenarios";
import { advisor } from "@/lib/api/endpoints";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Card,
  CardContent,
} from "@/components/ui/card";
import { Brain, Send, Loader2, AlertCircle, Bot, User } from "lucide-react";

interface Message {
  role: "user" | "assistant" | "system";
  content: string;
}

export default function ScenarioAdvisorPage() {
  const params = useParams();
  const id = params.id as string;
  const { data: scenario } = useScenario(id);

  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [advisorAvailable, setAdvisorAvailable] = useState<boolean | null>(null);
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
    setLoading(true);
    setMessages((prev) => [
      ...prev,
      { role: "system", content: "Analyzing your retirement scenario..." },
    ]);
    try {
      const { data } = await advisor.analyze(id);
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
          content: "Failed to analyze scenario. Make sure the AI advisor service is running.",
        },
      ]);
    }
    setLoading(false);
  };

  const handleSend = async () => {
    if (!input.trim()) return;
    const question = input.trim();
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: question }]);
    setLoading(true);
    try {
      const { data } = await advisor.question(id, question);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: data.answer },
      ]);
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: "system", content: "Failed to get a response. Please try again." },
      ]);
    }
    setLoading(false);
  };

  return (
    <div className="flex h-[calc(100vh-10rem)] flex-col space-y-4">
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
                <p className="text-lg font-medium">Ask about your retirement plan</p>
                <p className="mt-1 text-sm">
                  Try: &quot;What is my biggest risk?&quot; or &quot;Should I delay Social Security?&quot;
                </p>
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
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
