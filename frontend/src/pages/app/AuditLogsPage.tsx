import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PaginationBar } from "@/components/shared/PaginationBar";
import { Card } from "@/components/ui/card";
import { intelligenceService } from "@/services/intelligenceService";

export function AuditLogsPage() {
  const [page, setPage] = useState(1);

  const logsQuery = useQuery({
    queryKey: ["audit-logs", page],
    queryFn: () => intelligenceService.listAuditLogs(page),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Audit Logs</h1>
        <p className="text-sm text-slate-500">
          Administrator-only immutable trail of organization actions and approvals.
        </p>
      </div>

      <Card className="space-y-3">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 uppercase text-slate-500 dark:border-slate-800">
              <tr>
                <th className="py-2 pr-4">Timestamp</th>
                <th className="py-2 pr-4">Action</th>
                <th className="py-2 pr-4">Entity</th>
                <th className="py-2 pr-4">Actor</th>
                <th className="py-2">Metadata</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {logsQuery.data?.items.map((log) => (
                <tr key={log.id}>
                  <td className="py-2 pr-4 font-mono">
                    {log.created_at.slice(0, 19).replace("T", " ")}
                  </td>
                  <td className="py-2 pr-4 font-semibold">{log.action}</td>
                  <td className="py-2 pr-4">{log.entity_type}</td>
                  <td className="py-2 pr-4">{log.actor_email ?? "system"}</td>
                  <td className="py-2 font-mono text-slate-500">{JSON.stringify(log.metadata)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {logsQuery.data && (
          <PaginationBar
            page={logsQuery.data.page}
            totalPages={logsQuery.data.total_pages}
            total={logsQuery.data.total}
            onPageChange={setPage}
          />
        )}
      </Card>
    </div>
  );
}
