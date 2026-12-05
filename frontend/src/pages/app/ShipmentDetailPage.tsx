import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { operationsService } from "@/services/operationsService";

export function ShipmentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { activeRole } = useAuth();
  const canEdit = activeRole === "administrator" || activeRole === "logistics_manager";
  const queryClient = useQueryClient();

  const [eventType, setEventType] = useState("departed_facility");
  const [dataSource, setDataSource] = useState<"user_entered" | "simulated">("user_entered");
  const [desc, setDesc] = useState("");

  const shipmentQuery = useQuery({
    queryKey: ["shipment", id],
    queryFn: () => operationsService.getShipment(id!),
    enabled: Boolean(id),
  });

  const statusMutation = useMutation({
    mutationFn: (status: string) => operationsService.updateShipmentStatus(id!, status),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["shipment", id] }),
  });

  const eventMutation = useMutation({
    mutationFn: () =>
      operationsService.addShipmentEvent(id!, {
        event_type: eventType,
        data_source: dataSource,
        description: desc || undefined,
      }),
    onSuccess: () => {
      setDesc("");
      void queryClient.invalidateQueries({ queryKey: ["shipment", id] });
    },
  });

  const ship = shipmentQuery.data;
  if (shipmentQuery.isLoading) return <p className="text-sm text-slate-500">Loading shipment...</p>;
  if (!ship) return <p className="text-sm text-red-600">Shipment not found.</p>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link to="/app/shipments" className="text-xs font-medium text-brand-teal hover:underline">
            ← Back to Shipments
          </Link>
          <h1 className="mt-1 text-2xl font-semibold">{ship.tracking_number}</h1>
          <p className="text-xs text-slate-500">
            Order: {ship.order_number} • Mode: {ship.shipping_mode} • Cost: ${ship.shipping_cost}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={ship.status} />
          {canEdit && (
            <select
              value={ship.status}
              onChange={(e) => statusMutation.mutate(e.target.value)}
              className="h-8 rounded-md border border-slate-300 bg-white px-2 text-xs dark:border-slate-700 dark:bg-slate-950"
            >
              {[
                "pending",
                "dispatched",
                "in_transit",
                "out_for_delivery",
                "delivered",
                "delayed",
              ].map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
          )}
        </div>
      </div>

      {canEdit && (
        <Card className="space-y-3">
          <h2 className="text-base font-semibold">Record Tracking Event</h2>
          <p className="text-xs text-slate-500">
            Events are explicitly tagged as manually entered or simulated (not live carrier GPS).
          </p>
          <div className="grid gap-3 sm:grid-cols-4">
            <div className="space-y-1">
              <Label>Event Type</Label>
              <Input value={eventType} onChange={(e) => setEventType(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>Source Provenance</Label>
              <select
                value={dataSource}
                onChange={(e) => setDataSource(e.target.value as "user_entered" | "simulated")}
                className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                <option value="user_entered">Manual Entry</option>
                <option value="simulated">Simulated Event</option>
              </select>
            </div>
            <div className="space-y-1 sm:col-span-2">
              <Label>Notes</Label>
              <div className="flex gap-2">
                <Input
                  value={desc}
                  onChange={(e) => setDesc(e.target.value)}
                  placeholder="Checkpoint note..."
                />
                <Button variant="primary" onClick={() => eventMutation.mutate()}>
                  Log Event
                </Button>
              </div>
            </div>
          </div>
        </Card>
      )}

      <Card className="space-y-3">
        <h2 className="text-base font-semibold">Tracking Timeline</h2>
        {ship.events.length ? (
          <div className="divide-y divide-slate-200 text-sm dark:divide-slate-800">
            {ship.events.map((ev) => (
              <div key={ev.id} className="flex items-center justify-between py-2.5">
                <div>
                  <p className="font-medium capitalize">{ev.event_type.replace(/_/g, " ")}</p>
                  {ev.description && <p className="text-xs text-slate-500">{ev.description}</p>}
                </div>
                <div className="text-right text-xs text-slate-500">
                  <span className="mr-2 rounded border border-slate-200 px-1.5 py-0.5 uppercase">
                    {ev.data_source}
                  </span>
                  <span>{ev.event_timestamp.slice(0, 19).replace("T", " ")}</span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-sm text-slate-400">No tracking events logged yet.</p>
        )}
      </Card>
    </div>
  );
}
