import { Fragment, useEffect, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bot, Check, CloudRain, Copy, ExternalLink, Globe, Send, Trash2 } from "lucide-react";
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

function renderInlineMarkdown(text: string) {
  const tokens = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
  return tokens.map((tok, idx) => {
    if (tok.startsWith("`") && tok.endsWith("`") && tok.length >= 2) {
      return (
        <code
          key={idx}
          className="rounded bg-slate-200/80 px-1.5 py-0.5 font-mono text-[11px] font-medium text-brand-navy dark:bg-slate-800 dark:text-teal-300"
        >
          {tok.slice(1, -1)}
        </code>
      );
    }
    if (tok.startsWith("**") && tok.endsWith("**") && tok.length >= 4) {
      return (
        <strong key={idx} className="font-semibold text-slate-900 dark:text-white">
          {tok.slice(2, -2)}
        </strong>
      );
    }
    return <Fragment key={idx}>{tok}</Fragment>;
  });
}

function FormattedCopilotMarkdown({ content }: { content: string }) {
  const lines = content.split(/\r?\n/);
  const blocks: JSX.Element[] = [];
  let listItems: { ordered: boolean; text: string }[] = [];
  let tableRows: string[][] = [];

  const flushList = (keyPrefix: string) => {
    if (listItems.length === 0) return;
    const isOrdered = listItems[0].ordered;
    const Tag = isOrdered ? "ol" : "ul";
    blocks.push(
      <Tag
        key={`${keyPrefix}-list`}
        className={`space-y-1.5 pl-4 ${isOrdered ? "list-decimal" : "list-disc"} text-slate-700 dark:text-slate-300`}
      >
        {listItems.map((item, i) => (
          <li key={i} className="leading-relaxed">
            {renderInlineMarkdown(item.text)}
          </li>
        ))}
      </Tag>
    );
    listItems = [];
  };

  const flushTable = (keyPrefix: string) => {
    if (tableRows.length === 0) return;
    const [header, ...body] = tableRows;
    const cleanBody = body.filter((row) => !row.every((cell) => /^:?-{2,}:?$/.test(cell.trim())));
    blocks.push(
      <div
        key={`${keyPrefix}-table`}
        className="overflow-x-auto rounded border border-slate-200 dark:border-slate-800"
      >
        <table className="w-full text-left text-[11px]">
          <thead className="bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200">
            <tr>
              {header.map((h, i) => (
                <th key={i} className="px-2.5 py-1.5 font-semibold">
                  {renderInlineMarkdown(h.trim())}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {cleanBody.map((r, rIdx) => (
              <tr key={rIdx}>
                {r.map((cell, cIdx) => (
                  <td key={cIdx} className="px-2.5 py-1.5">
                    {renderInlineMarkdown(cell.trim())}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
    tableRows = [];
  };

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trim();
    if (!line) {
      flushList(`l-${idx}`);
      flushTable(`t-${idx}`);
      return;
    }

    if (line.startsWith("|") && line.endsWith("|")) {
      flushList(`l-${idx}`);
      const cells = line.slice(1, -1).split("|");
      tableRows.push(cells);
      return;
    }
    flushTable(`t-${idx}`);

    const h4 = line.match(/^####\s+(.+)/);
    if (h4) {
      flushList(`l-${idx}`);
      blocks.push(
        <h4
          key={`h4-${idx}`}
          className="pt-1 text-xs font-semibold uppercase tracking-wide text-brand-teal"
        >
          {renderInlineMarkdown(h4[1])}
        </h4>
      );
      return;
    }

    const h3 = line.match(/^#{1,3}\s+(.+)/);
    if (h3) {
      flushList(`l-${idx}`);
      blocks.push(
        <h3 key={`h3-${idx}`} className="text-sm font-semibold text-brand-navy dark:text-white">
          {renderInlineMarkdown(h3[1])}
        </h3>
      );
      return;
    }

    const bullet = line.match(/^[-*]\s+(.+)/);
    if (bullet) {
      listItems.push({ ordered: false, text: bullet[1] });
      return;
    }

    const num = line.match(/^\d+\.\s+(.+)/);
    if (num) {
      listItems.push({ ordered: true, text: num[1] });
      return;
    }

    flushList(`l-${idx}`);
    blocks.push(
      <p key={`p-${idx}`} className="leading-relaxed text-slate-700 dark:text-slate-300">
        {renderInlineMarkdown(line)}
      </p>
    );
  });

  flushList("end");
  flushTable("end");

  return <div className="space-y-2.5 text-xs">{blocks}</div>;
}

export function CopilotDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const navigate = useNavigate();
  const [question, setQuestion] = useState("");
  const [includeWeb, setIncludeWeb] = useState(false);
  const [includeWeather, setIncludeWeather] = useState(true);
  const [messages, setMessages] = useState<CopilotMessage[]>([]);
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  const capsQuery = useQuery({
    queryKey: ["intel-capabilities"],
    queryFn: intelService.getCapabilities,
    enabled: open,
  });

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [messages.length, open]);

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

  const copyAnswer = async (text: string, idx: number) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedIdx(idx);
      setTimeout(() => setCopiedIdx(null), 1500);
    } catch {
      // Clipboard unavailable in non-HTTPS contexts
    }
  };

  return (
    <DetailDrawer
      open={open}
      onClose={onClose}
      wide
      title="SupplyMesh Grounded Copilot"
      subtitle="Tenant-scoped SQL retrieval + TF-IDF docs + Open-Meteo / GDELT / Tavily + Groq"
    >
      <div className="flex h-full flex-col gap-3">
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
            {messages.length > 0 && (
              <button
                type="button"
                onClick={() => setMessages([])}
                className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-slate-500 hover:bg-slate-200/70 dark:hover:bg-slate-800"
                title="Clear conversation"
              >
                <Trash2 className="h-3 w-3" /> Clear
              </button>
            )}
          </div>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto pr-1">
          {messages.length === 0 && (
            <div className="space-y-3">
              <p className="text-xs leading-relaxed text-slate-500">
                Ask questions grounded directly in your active organization&apos;s Neon records, ML
                model metrics, documentation, and live weather/news feeds.
              </p>
              <div className="grid gap-2 sm:grid-cols-2">
                {STARTER_PROMPTS.map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => submitQuestion(p)}
                    className="rounded-md border border-slate-200 bg-white px-3 py-2.5 text-left text-xs leading-snug text-slate-700 transition-colors hover:border-brand-teal hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, idx) =>
            msg.role === "user" ? (
              <div key={idx} className="flex justify-end">
                <div className="max-w-[85%] rounded-lg bg-brand-navy px-3.5 py-2.5 text-xs leading-relaxed text-white dark:bg-brand-teal">
                  {msg.content}
                </div>
              </div>
            ) : (
              <div
                key={idx}
                className="space-y-3 rounded-lg border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-950"
              >
                <div className="flex items-center justify-between border-b border-slate-200/80 pb-2 text-[11px] dark:border-slate-800">
                  <span className="flex items-center gap-1.5 font-mono font-medium text-slate-500">
                    <Bot className="h-3.5 w-3.5 text-brand-teal" />
                    {msg.meta?.model ?? "SupplyMesh Copilot"}
                  </span>
                  <button
                    type="button"
                    onClick={() => void copyAnswer(msg.content, idx)}
                    className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-slate-500 hover:bg-slate-200/70 dark:hover:bg-slate-800"
                  >
                    {copiedIdx === idx ? (
                      <>
                        <Check className="h-3 w-3 text-emerald-600" /> Copied
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3" /> Copy
                      </>
                    )}
                  </button>
                </div>

                <FormattedCopilotMarkdown content={msg.content} />

                {msg.meta && (
                  <div className="space-y-2 border-t border-slate-200 pt-2.5 dark:border-slate-800">
                    {msg.meta.warning && (
                      <p className="rounded bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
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
            )
          )}

          {askMutation.isPending && (
            <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-950">
              <div className="h-3 w-40 animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
              <div className="h-3 w-full animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
              <div className="h-3 w-3/4 animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
            </div>
          )}
          {err && <div className="rounded-md bg-red-50 p-2.5 text-xs text-red-700">{err}</div>}
          <div ref={endRef} />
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
