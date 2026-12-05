import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { extractApiError, tokenStorage } from "@/lib/api";
import { authService } from "@/services/authService";

const schema = z.object({
  name: z.string().min(2, "Organization name is required."),
  slug: z
    .string()
    .min(2)
    .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, "Slug must use lowercase letters, numbers, and hyphens."),
  base_currency: z.string().length(3, "3-letter ISO currency code (e.g., USD)."),
  timezone: z.string().min(2, "Timezone is required."),
});

type Values = z.infer<typeof schema>;

export function OnboardingPage() {
  const { refreshMe } = useAuth();
  const navigate = useNavigate();
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const {
    register,
    setValue,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      base_currency: "USD",
      timezone: "UTC",
    },
  });

  const handleNameChange = (value: string) => {
    const slug = value
      .toLowerCase()
      .trim()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "");
    setValue("slug", slug, { shouldValidate: true });
  };

  const onSubmit = async (values: Values) => {
    setErrorMsg(null);
    try {
      const org = await authService.createOrganization({
        ...values,
        base_currency: values.base_currency.toUpperCase(),
      });
      tokenStorage.setOrgId(org.id);
      await refreshMe();
      navigate("/app/dashboard", { replace: true });
    } catch (err) {
      setErrorMsg(extractApiError(err, "Unable to create organization."));
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-brand-light px-4 dark:bg-brand-dark">
      <Card className="w-full max-w-lg space-y-6">
        <div>
          <span className="text-sm font-semibold text-brand-teal">SupplyMesh AI Onboarding</span>
          <h1 className="mt-1 text-2xl font-bold">Create your organization</h1>
          <p className="mt-1 text-sm text-slate-500">
            Every organization has isolated inventory, orders, forecasts, and risk alerts.
          </p>
        </div>

        {errorMsg && (
          <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{errorMsg}</div>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="org-name">Organization Name</Label>
            <Input
              id="org-name"
              placeholder="Global Meridian Logistics"
              {...register("name", {
                onChange: (e) => handleNameChange(e.target.value),
              })}
            />
            {errors.name && <p className="text-xs text-brand-danger">{errors.name.message}</p>}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="org-slug">Organization Slug</Label>
            <Input id="org-slug" placeholder="global-meridian-logistics" {...register("slug")} />
            {errors.slug && <p className="text-xs text-brand-danger">{errors.slug.message}</p>}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="org-currency">Base Currency</Label>
              <Input id="org-currency" maxLength={3} {...register("base_currency")} />
              {errors.base_currency && (
                <p className="text-xs text-brand-danger">{errors.base_currency.message}</p>
              )}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="org-tz">Timezone</Label>
              <Input id="org-tz" placeholder="UTC" {...register("timezone")} />
              {errors.timezone && (
                <p className="text-xs text-brand-danger">{errors.timezone.message}</p>
              )}
            </div>
          </div>

          <Button type="submit" variant="primary" className="w-full" disabled={isSubmitting}>
            {isSubmitting ? "Provisioning workspace..." : "Create Organization Workspace"}
          </Button>
        </form>
      </Card>
    </div>
  );
}
