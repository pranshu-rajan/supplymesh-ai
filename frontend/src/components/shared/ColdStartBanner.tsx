import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { coldStartEvents } from "@/lib/api";

export function ColdStartBanner() {
  const [waking, setWaking] = useState(false);

  useEffect(() => {
    const unsubscribe = coldStartEvents.subscribe(setWaking);
    return unsubscribe;
  }, []);

  if (!waking) return null;

  return (
    <div
      role="status"
      className="flex items-center gap-2 border-b border-blue-200 bg-blue-50 px-6 py-2 text-xs font-medium text-blue-900 dark:border-blue-900/40 dark:bg-blue-950/40 dark:text-blue-200"
    >
      <Loader2 className="h-3.5 w-3.5 animate-spin" />
      <span>
        Connecting to backend service (free-tier Render cold starts may take 20–40 seconds)...
      </span>
    </div>
  );
}
