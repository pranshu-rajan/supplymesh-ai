import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { extractApiError } from "@/lib/api";
import { authService } from "@/services/authService";

const schema = z.object({
  token: z.string().min(16, "Valid reset token is required."),
  new_password: z.string().min(8, "Password must be at least 8 characters."),
});

type Values = z.infer<typeof schema>;

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { token: searchParams.get("token") ?? "" },
  });

  const onSubmit = async (values: Values) => {
    setErrorMsg(null);
    try {
      await authService.resetPassword(values);
      navigate("/login", { replace: true });
    } catch (err) {
      setErrorMsg(extractApiError(err, "Password reset failed."));
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-brand-light px-4 dark:bg-brand-dark">
      <Card className="w-full max-w-md space-y-5">
        <div>
          <Link to="/login" className="text-sm font-medium text-brand-teal hover:underline">
            ← Back to Sign In
          </Link>
          <h1 className="mt-2 text-2xl font-bold">Choose a new password</h1>
        </div>

        {errorMsg && (
          <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{errorMsg}</div>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="rp-token">Reset Token</Label>
            <Input id="rp-token" {...register("token")} />
            {errors.token && <p className="text-xs text-brand-danger">{errors.token.message}</p>}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="rp-password">New Password</Label>
            <Input id="rp-password" type="password" {...register("new_password")} />
            {errors.new_password && (
              <p className="text-xs text-brand-danger">{errors.new_password.message}</p>
            )}
          </div>
          <Button type="submit" className="w-full" disabled={isSubmitting}>
            {isSubmitting ? "Updating password..." : "Update Password"}
          </Button>
        </form>
      </Card>
    </div>
  );
}
