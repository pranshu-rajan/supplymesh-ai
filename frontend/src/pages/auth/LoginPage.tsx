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

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(1, "Password is required."),
});

type LoginFormValues = z.infer<typeof loginSchema>;

export function LoginPage() {
  const { login, loginDemo } = useAuth();
  const navigate = useNavigate();
  const [serverError, setServerError] = useState<string | null>(null);
  const [demoLoading, setDemoLoading] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (values: LoginFormValues) => {
    setServerError(null);
    try {
      const me = await login(values.email, values.password);
      navigate(me.memberships.length > 0 ? "/app/dashboard" : "/onboarding", { replace: true });
    } catch (err) {
      setServerError(extractApiError(err, "Login failed."));
    }
  };

  const handleDemoLogin = async () => {
    setServerError(null);
    setDemoLoading(true);
    try {
      await loginDemo();
      navigate("/app/dashboard", { replace: true });
    } catch (err) {
      setServerError(extractApiError(err, "Unable to start demo session."));
    } finally {
      setDemoLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-brand-light px-4 dark:bg-brand-dark">
      <Card className="w-full max-w-md space-y-6">
        <div>
          <Link to="/" className="text-sm font-semibold text-brand-teal">
            SupplyMesh AI
          </Link>
          <h1 className="mt-2 text-2xl font-bold text-brand-navy dark:text-white">Sign in</h1>
          <p className="mt-1 text-sm text-slate-500">
            Access your organization workspace or explore in read-only Demo Mode.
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

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="login-email">Email</Label>
            <Input
              id="login-email"
              type="email"
              placeholder="you@company.com"
              {...register("email")}
            />
            {errors.email && <p className="text-xs text-brand-danger">{errors.email.message}</p>}
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <Label htmlFor="login-password">Password</Label>
              <Link to="/forgot-password" className="text-xs text-brand-blue hover:underline">
                Forgot password?
              </Link>
            </div>
            <Input id="login-password" type="password" {...register("password")} />
            {errors.password && (
              <p className="text-xs text-brand-danger">{errors.password.message}</p>
            )}
          </div>

          <Button type="submit" className="w-full" disabled={isSubmitting}>
            {isSubmitting ? "Signing in..." : "Sign In"}
          </Button>
        </form>

        <div className="border-t border-slate-200 pt-4 dark:border-slate-800">
          <Button
            type="button"
            variant="outline"
            className="w-full"
            onClick={handleDemoLogin}
            disabled={demoLoading}
          >
            {demoLoading ? "Starting Demo Session..." : "Try Read-Only Demo Viewer"}
          </Button>
        </div>

        <p className="text-center text-sm text-slate-500">
          New to SupplyMesh AI?{" "}
          <Link to="/register" className="font-medium text-brand-teal hover:underline">
            Create an account
          </Link>
        </p>
      </Card>
    </div>
  );
}
