import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { extractApiError } from "@/lib/api";
import { authService } from "@/services/authService";

const schema = z.object({
  full_name: z.string().min(2, "Full name must be at least 2 characters."),
  avatar_url: z.string().optional(),
});

type Values = z.infer<typeof schema>;

export function ProfilePage() {
  const { user, activeRole, refreshMe } = useAuth();
  const [message, setMessage] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const isDemo = activeRole === "demo_viewer";

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    values: {
      full_name: user?.full_name ?? "",
      avatar_url: user?.avatar_url ?? "",
    },
  });

  const onSubmit = async (values: Values) => {
    setMessage(null);
    setErrorMsg(null);
    try {
      await authService.updateProfile(values);
      await refreshMe();
      setMessage("Profile updated.");
    } catch (err) {
      setErrorMsg(extractApiError(err, "Failed to update profile."));
    }
  };

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">User Profile</h1>
        <p className="text-sm text-slate-500">
          Manage your account identity and organization memberships.
        </p>
      </div>

      <Card className="space-y-4">
        <h2 className="text-base font-semibold">Personal Details</h2>
        {message && (
          <div className="rounded-md bg-teal-50 p-3 text-sm text-teal-800">{message}</div>
        )}
        {errorMsg && (
          <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{errorMsg}</div>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="space-y-1.5">
            <Label>Email</Label>
            <Input value={user?.email ?? ""} disabled />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="prof-name">Full Name</Label>
            <Input id="prof-name" disabled={isDemo} {...register("full_name")} />
            {errors.full_name && (
              <p className="text-xs text-brand-danger">{errors.full_name.message}</p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="prof-avatar">Avatar URL (optional)</Label>
            <Input id="prof-avatar" disabled={isDemo} {...register("avatar_url")} />
          </div>

          <Button type="submit" disabled={isDemo || isSubmitting}>
            {isDemo ? "Read-Only in Demo Mode" : isSubmitting ? "Saving..." : "Save Profile"}
          </Button>
        </form>
      </Card>

      <Card className="space-y-3">
        <h2 className="text-base font-semibold">Organization Memberships</h2>
        <div className="divide-y divide-slate-200 dark:divide-slate-800">
          {user?.memberships.map((m) => (
            <div key={m.membership_id} className="flex items-center justify-between py-2.5 text-sm">
              <div>
                <p className="font-medium">{m.organization_name}</p>
                <p className="text-xs text-slate-500">{m.organization_slug}</p>
              </div>
              <span className="rounded-md border border-slate-200 px-2 py-0.5 text-xs font-medium capitalize dark:border-slate-700">
                {m.role.replace(/_/g, " ")}
              </span>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
