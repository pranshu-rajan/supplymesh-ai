import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { extractApiError } from "@/lib/api";
import { authService } from "@/services/authService";
import { intelligenceService } from "@/services/intelligenceService";
import type { UserRole } from "@/types/auth";

const ASSIGNABLE_ROLES: { value: UserRole; label: string }[] = [
  { value: "administrator", label: "Administrator" },
  { value: "supply_chain_manager", label: "Supply Chain Manager" },
  { value: "warehouse_manager", label: "Warehouse Manager" },
  { value: "logistics_manager", label: "Logistics Manager" },
  { value: "data_analyst", label: "Data Analyst" },
];

export function SettingsPage() {
  const { activeMembership, activeRole, user } = useAuth();
  const queryClient = useQueryClient();
  const isAdmin = activeRole === "administrator";

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<UserRole>("data_analyst");
  const [orgName, setOrgName] = useState(activeMembership?.organization_name ?? "");
  const [weights, setWeights] = useState<Record<string, number>>({
    on_time_delivery: 35,
    product_quality: 25,
    lead_time_consistency: 20,
    cost_competitiveness: 10,
    fulfillment: 10,
  });
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useQuery({
    queryKey: ["supplier-weights", activeMembership?.organization_id],
    queryFn: async () => {
      const w = await intelligenceService.getSupplierWeights();
      setWeights(w);
      return w;
    },
    enabled: Boolean(activeMembership),
  });

  const saveWeightsMutation = useMutation({
    mutationFn: () => intelligenceService.updateSupplierWeights(weights),
    onSuccess: () => {
      setFeedback("Supplier scoring weights saved.");
      setErrorMsg(null);
    },
    onError: (err) => setErrorMsg(extractApiError(err, "Weights must sum to 100%.")),
  });

  const membersQuery = useQuery({
    queryKey: ["members", activeMembership?.organization_id],
    queryFn: authService.listMembers,
    enabled: Boolean(activeMembership),
  });

  const inviteMutation = useMutation({
    mutationFn: () => authService.inviteMember({ email: inviteEmail, role: inviteRole }),
    onSuccess: () => {
      setInviteEmail("");
      setFeedback("Member added to organization.");
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["members"] });
    },
    onError: (err) => setErrorMsg(extractApiError(err, "Unable to add member.")),
  });

  const updateMemberMutation = useMutation({
    mutationFn: ({ id, role }: { id: string; role: UserRole }) =>
      authService.updateMember(id, { role }),
    onSuccess: () => {
      setFeedback("Member role updated.");
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["members"] });
    },
    onError: (err) => setErrorMsg(extractApiError(err, "Unable to update member.")),
  });

  const updateOrgMutation = useMutation({
    mutationFn: () => authService.updateCurrentOrganization({ name: orgName }),
    onSuccess: () => {
      setFeedback("Organization settings saved.");
      setErrorMsg(null);
    },
    onError: (err) => setErrorMsg(extractApiError(err, "Unable to update organization.")),
  });

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Organization Settings</h1>
        <p className="text-sm text-slate-500">
          Manage workspace metadata and role-based access control for{" "}
          <strong>{activeMembership?.organization_name}</strong>.
        </p>
      </div>

      {feedback && (
        <div className="rounded-md bg-teal-50 p-3 text-sm text-teal-800">{feedback}</div>
      )}
      {errorMsg && <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{errorMsg}</div>}

      <Card className="space-y-4">
        <h2 className="text-base font-semibold">Workspace Profile</h2>
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-[240px] flex-1 space-y-1.5">
            <Label htmlFor="settings-org-name">Organization Name</Label>
            <Input
              id="settings-org-name"
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
              disabled={!isAdmin}
            />
          </div>
          <Button
            disabled={!isAdmin || updateOrgMutation.isPending}
            onClick={() => updateOrgMutation.mutate()}
          >
            {isAdmin ? "Save Name" : "Admin Only"}
          </Button>
        </div>
      </Card>

      {isAdmin && (
        <Card className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold">Supplier Reliability Scoring Weights (%)</h2>
            <span className="text-xs text-slate-500">
              Total: {Object.values(weights).reduce((a, b) => a + b, 0)}% (must equal 100%)
            </span>
          </div>
          <div className="grid gap-3 sm:grid-cols-5">
            {Object.entries(weights).map(([key, val]) => (
              <div key={key} className="space-y-1">
                <Label className="capitalize">{key.replace(/_/g, " ")}</Label>
                <Input
                  type="number"
                  min={0}
                  max={100}
                  value={val}
                  onChange={(e) =>
                    setWeights((prev) => ({ ...prev, [key]: Number(e.target.value) }))
                  }
                />
              </div>
            ))}
          </div>
          <Button
            size="sm"
            disabled={saveWeightsMutation.isPending}
            onClick={() => saveWeightsMutation.mutate()}
          >
            Save Scoring Weights
          </Button>
        </Card>
      )}

      {isAdmin && (
        <Card className="space-y-4">
          <h2 className="text-base font-semibold">Add Registered Member</h2>
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1.5 sm:col-span-1">
              <Label htmlFor="invite-email">User Email</Label>
              <Input
                id="invite-email"
                type="email"
                placeholder="colleague@company.com"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="invite-role">Role</Label>
              <select
                id="invite-role"
                value={inviteRole}
                onChange={(e) => setInviteRole(e.target.value as UserRole)}
                className="flex h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                {ASSIGNABLE_ROLES.map((r) => (
                  <option key={r.value} value={r.value}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end">
              <Button
                className="w-full"
                disabled={!inviteEmail || inviteMutation.isPending}
                onClick={() => inviteMutation.mutate()}
              >
                Add Member
              </Button>
            </div>
          </div>
        </Card>
      )}

      <Card className="space-y-4">
        <h2 className="text-base font-semibold">Organization Members</h2>
        {membersQuery.isLoading ? (
          <p className="text-sm text-slate-500">Loading members...</p>
        ) : (
          <div className="divide-y divide-slate-200 dark:divide-slate-800">
            {membersQuery.data?.map((member) => (
              <div
                key={member.id}
                className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm"
              >
                <div>
                  <p className="font-medium">{member.full_name}</p>
                  <p className="text-xs text-slate-500">{member.email}</p>
                </div>
                <div className="flex items-center gap-2">
                  {isAdmin && member.user_id !== user?.id && member.role !== "demo_viewer" ? (
                    <select
                      aria-label={`Role for ${member.email}`}
                      value={member.role}
                      onChange={(e) =>
                        updateMemberMutation.mutate({
                          id: member.id,
                          role: e.target.value as UserRole,
                        })
                      }
                      className="h-8 rounded-md border border-slate-300 bg-white px-2 text-xs dark:border-slate-700 dark:bg-slate-950"
                    >
                      {ASSIGNABLE_ROLES.map((r) => (
                        <option key={r.value} value={r.value}>
                          {r.label}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <span className="rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium capitalize dark:border-slate-700">
                      {member.role.replace(/_/g, " ")}
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
