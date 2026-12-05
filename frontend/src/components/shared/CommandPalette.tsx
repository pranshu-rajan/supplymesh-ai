import { useEffect, useMemo, useState } from "react";
import { ArrowRight, Bot, Moon, Search, Sun } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "@/hooks/useAuth";
import { canAccessNavItem, NAV_ITEMS } from "@/lib/navigation";

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  onOpenCopilot: () => void;
  darkMode: boolean;
  onToggleTheme: () => void;
}

export function CommandPalette({
  open,
  onClose,
  onOpenCopilot,
  darkMode,
  onToggleTheme,
}: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const navigate = useNavigate();
  const { activeRole } = useAuth();

  const routes = useMemo(() => {
    const q = query.trim().toLowerCase();
    return NAV_ITEMS.filter((item) => canAccessNavItem(item, activeRole)).filter((item) =>
      !q ? true : item.label.toLowerCase().includes(q) || item.to.toLowerCase().includes(q)
    );
  }, [activeRole, query]);

  useEffect(() => {
    if (!open) {
      setQuery("");
      return;
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh]">
      <div
        aria-hidden="true"
        className="fixed inset-0 bg-slate-950/50 backdrop-blur-[1px]"
        onClick={onClose}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Command palette"
        className="relative z-10 w-full max-w-lg overflow-hidden rounded-lg border border-slate-200 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="flex items-center gap-2 border-b border-slate-200 px-3.5 py-2.5 dark:border-slate-800">
          <Search className="h-4 w-4 text-slate-400" />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to workspace module or run an action..."
            className="w-full bg-transparent text-sm outline-none placeholder:text-slate-400 dark:text-slate-100"
          />
          <kbd className="rounded border border-slate-200 px-1.5 py-0.5 font-mono text-[10px] text-slate-500 dark:border-slate-700">
            ESC
          </kbd>
        </div>

        <div className="max-h-80 overflow-y-auto p-2 text-sm">
          <p className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            Quick Actions
          </p>
          <button
            type="button"
            onClick={() => {
              onClose();
              onOpenCopilot();
            }}
            className="flex w-full items-center justify-between rounded-md px-2.5 py-2 text-left hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <span className="flex items-center gap-2 font-medium text-brand-teal">
              <Bot className="h-4 w-4" /> Ask SupplyMesh Copilot (RAG)
            </span>
            <ArrowRight className="h-3.5 w-3.5 text-slate-400" />
          </button>
          <button
            type="button"
            onClick={() => {
              onToggleTheme();
              onClose();
            }}
            className="flex w-full items-center justify-between rounded-md px-2.5 py-2 text-left hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <span className="flex items-center gap-2">
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              Switch to {darkMode ? "Light" : "Dark"} Theme
            </span>
          </button>

          <p className="mt-2 px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            Modules
          </p>
          {routes.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.to}
                type="button"
                onClick={() => {
                  navigate(item.to);
                  onClose();
                }}
                className="flex w-full items-center justify-between rounded-md px-2.5 py-2 text-left hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4 text-slate-500" />
                  <span>{item.label}</span>
                </span>
                <span className="font-mono text-[11px] text-slate-400">{item.to}</span>
              </button>
            );
          })}
          {routes.length === 0 && (
            <p className="px-2.5 py-4 text-center text-xs text-slate-400">
              No matching modules found.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
