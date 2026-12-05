import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bot, CloudRain, ExternalLink, Globe, Send } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { DetailDrawer } from "@/components/shared/DetailDrawer";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { extractApiError } from "@/lib/api";
import { intelService, type CopilotAskResponse } from "@/services/intelService";

interface CopilotMessage {
  role: "user" | "assistant";
  content: string;
  meta?: Omit<CopilotAskResponse, "answer">;
}

const STARTER_PROMPTS = [
  "Which SKUs are below reorder level and what actions should we prioritize?",
  "Summarize our highest delay-risk shipments and supplier reliability risks.",
  "How does SupplyMesh calculate Safety Stock, ROP, EOQ, and MILP allocation?",
  "Check live warehouse weather and global port disruption risks.",
];

export function CopilotDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const navigate = useNavigate();
  const [question, setQuestion] = useState("");
  const [includeWeb, setIncludeWeb] = useState(false);
  const [includeWeather, setIncludeWeather] = useState(true);
  const [messages, setMessages] = useState<CopilotMessage[]>([]);
  const [err, setErr] = useState<string | null>(null);

  const capsQuery = useQuery({
    queryKey: ["intel-capabilities"],
    queryFn: intelService.getCapabilities,
    enabled: open,
  });

  const askMutation = useMutation({
    mutationFn: (q: string) =>
      intelService.askCopilot({
        question: q,
        include_web_intel: includeWeb,
        include_weather: includeWeather,
        conversation_history: messages.slice(-4).map((m) => ({
          role: m.role,
          content: m.content,
        })),
      }),
    onSuccess: (res) => {
      setErr(null);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.answer,
          meta: {
            provider: res.provider,
            model: res.model,
            grounded_sources: res.grounded_sources,
            citations: res.citations,
            warning: res.warning,
          },
        },
      ]);
    },
    onError: (e) => setErr(extractApiError(e, "Failed to query SupplyMesh Copilot.")),
  });

  const submitQuestion = (text?: string) => {
    const q = (text ?? question).trim();
    if (q.length < 3 || askMutation.isPending) return;
    setMessages((prev) => [...prev, { role: "user", content: q }]);
    if (!text) setQuestion("");
    askMutation.mutate(q);
  };

  return (
    <DetailDrawer
      open={open}
      onClose={onClose}
      title="SupplyMesh Grounded Copilot"
      subtitle="Tenant-scoped SQL retrieval + TF-IDF docs + Open-Meteo / GDELT / Tavily + Groq"
    >
      <div className="flex h-full flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-950">
          <div className="flex items-center gap-2">
            <Bot className="h-3.5 w-3.5 text-brand-teal" />
            <span className="font-medium">
              {capsQuery.data?.groq_configured
                ? `Groq (${capsQuery.data.groq_model})`
                : "Grounded Local Briefing Mode"}
            </span>
          </div>
          <div className="flex items-center gap-3">
            <label className="flex cursor-pointer items-center gap-1.5 text-[11px]">
              <input
                type="checkbox"
                checked={includeWeather}
                onChange={(e) => setIncludeWeather(e.target.checked)}
              />
              <CloudRain className="h-3 w-3 text-brand-blue" />
              <span>Weather</span>
            </label>
            <label className="flex cursor-pointer items-center gap-1.5 text-[11px]">
              <input
                type="checkbox"
                checked={includeWeb}
                onChange={(e) => setIncludeWeb(e.target.checked)}
              />
              <Globe className="h-3 w-3 text-brand-teal" />
              <span>Web News</span>
            </label>
          </div>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto pr-1">
          {messages.length === 0 && (
            <div className="space-y-3">
              <p className="text-xs text-slate-500">
                Ask questions grounded directly in your active organization&apos;s Neon records, ML
                model metrics, documentation, and live weather/news feeds.
              </p>
              <div className="grid gap-2">
                {STARTER_PROMPTS.map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => submitQuestion(p)}
                    className="rounded-md border border-slate-200 bg-white px-3 py-2 text-left text-xs text-slate-700 transition-colors hover:border-brand-teal hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, idx) => (
            <div
              key={idx}
              className={
                msg.role === "user"
                  ? "ml-8 rounded-lg bg-brand-navy px-3.5 py-2.5 text-xs text-white dark:bg-brand-teal"
                  : "space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs dark:border-slate-800 dark:bg-slate-950"
              }
            >
              <div className="whitespace-pre-wrap leading-relaxed">{msg.content}</div>
              {msg.meta && (
                <div className="space-y-2 border-t border-slate-200 pt-2 dark:border-slate-800">
                  {msg.meta.warning && (
                    <p className="text-[11px] text-amber-700 dark:text-amber-400">
                      {msg.meta.warning}
                    </p>
                  )}
                  <div className="flex flex-wrap gap-1.5">
                    {msg.meta.citations.map((c, cIdx) =>
                      c.url ? (
                        <a
                          key={cIdx}
                          href={c.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-0.5 text-[10px] text-brand-blue hover:underline dark:border-slate-700 dark:bg-slate-900"
                        >
                          {c.label}
                          <ExternalLink className="h-2.5 w-2.5" />
                        </a>
                      ) : (
                        <button
                          key={cIdx}
                          type="button"
                          onClick={() => {
                            if (c.route) {
                              navigate(c.route);
                              onClose();
                            }
                          }}
                          className="inline-flex items-center rounded border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-medium text-slate-700 hover:border-brand-teal dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
                        >
                          {c.label}
                        </button>
                      )
                    )}
                  </div>
                </div>
              )}
            </div>
          ))}
          {askMutation.isPending && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-950">
              Retrieving tenant records and synthesizing grounded briefing...
            </div>
          )}
          {err && <div className="rounded-md bg-red-50 p-2.5 text-xs text-red-700">{err}</div>}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            submitQuestion();
          }}
          className="flex gap-2 border-t border-slate-200 pt-3 dark:border-slate-800"
        >
          <Input
            aria-label="Ask SupplyMesh Copilot"
            placeholder="Ask about stockouts, delays, EOQ, or disruptions..."
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            className="text-xs"
          />
          <Button
            type="submit"
            variant="primary"
            size="sm"
            disabled={question.trim().length < 3 || askMutation.isPending}
          >
            <Send className="h-3.5 w-3.5" />
          </Button>
        </form>
      </div>
    </DetailDrawer>
  );
}
