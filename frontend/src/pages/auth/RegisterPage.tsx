import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Link, useNavigate } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { extractApiError } from "@/lib/api";
import { authService } from "@/services/authService";

const registerSchema = z.object({
  full_name: z.string().min(2, "Full name must be at least 2 characters."),
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(8, "Password must be at least 8 characters."),
});

type RegisterFormValues = z.infer<typeof registerSchema>;

export function RegisterPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [serverError, setServerError] = useState<string | null>(null);
  const [verifyPreview, setVerifyPreview] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
  });

  const onSubmit = async (values: RegisterFormValues) => {
    setServerError(null);
    try {
      const created = await authService.register(values);
      if (created.verification_token_preview) {
        await authService.verifyEmail(created.verification_token_preview);
        setVerifyPreview(created.verification_token_preview);
      }
      await login(values.email, values.password);
      navigate("/onboarding", { replace: true });
    } catch (err) {
      setServerError(extractApiError(err, "Registration failed."));
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-brand-light px-4 dark:bg-brand-dark">
      <Card className="w-full max-w-md space-y-6">
        <div>
          <Link to="/" className="text-sm font-semibold text-brand-teal">
            SupplyMesh AI
          </Link>
          <h1 className="mt-2 text-2xl font-bold text-brand-navy dark:text-white">
            Create your account
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Start by registering your user profile, then create your organization.
          </p>
        </div>

        {serverError && (
          <div
            role="alert"
            className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
          >
            {serverError}
          </div>
        )}

        {verifyPreview && (
          <div className="rounded-md border border-teal-200 bg-teal-50 px-3 py-2 text-xs text-teal-800">
            Development email verification completed automatically.
          </div>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="reg-name">Full Name</Label>
            <Input id="reg-name" placeholder="Alex Rivera" {...register("full_name")} />
            {errors.full_name && (
              <p className="text-xs text-brand-danger">{errors.full_name.message}</p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="reg-email">Work Email</Label>
            <Input
              id="reg-email"
              type="email"
              placeholder="alex@company.com"
              {...register("email")}
            />
            {errors.email && <p className="text-xs text-brand-danger">{errors.email.message}</p>}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="reg-password">Password</Label>
            <Input id="reg-password" type="password" {...register("password")} />
            {errors.password && (
              <p className="text-xs text-brand-danger">{errors.password.message}</p>
            )}
          </div>

          <Button type="submit" variant="primary" className="w-full" disabled={isSubmitting}>
            {isSubmitting ? "Creating account..." : "Create Account"}
          </Button>
        </form>

        <p className="text-center text-sm text-slate-500">
          Already registered?{" "}
          <Link to="/login" className="font-medium text-brand-teal hover:underline">
            Sign in
          </Link>
        </p>
      </Card>
    </div>
  );
}
