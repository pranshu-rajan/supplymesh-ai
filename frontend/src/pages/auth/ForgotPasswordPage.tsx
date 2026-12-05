import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Link } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { extractApiError } from "@/lib/api";
import { authService } from "@/services/authService";

const schema = z.object({
  email: z.string().email("Enter a valid email address."),
});

type Values = z.infer<typeof schema>;

export function ForgotPasswordPage() {
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [tokenPreview, setTokenPreview] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema) });

  const onSubmit = async (values: Values) => {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const resp = await authService.forgotPassword(values.email);
      setStatusMsg(resp.message);
      setTokenPreview(resp.reset_token_preview);
    } catch (err) {
      setErrorMsg(extractApiError(err));
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-brand-light px-4 dark:bg-brand-dark">
      <Card className="w-full max-w-md space-y-5">
        <div>
          <Link to="/login" className="text-sm font-medium text-brand-teal hover:underline">
            ← Back to Sign In
          </Link>
          <h1 className="mt-2 text-2xl font-bold">Reset your password</h1>
        </div>

        {errorMsg && (
          <div className="rounded-md bg-red-50 p-3 text-sm text-red-700">{errorMsg}</div>
        )}
        {statusMsg && (
          <div className="space-y-2 rounded-md bg-teal-50 p-3 text-sm text-teal-800">
            <p>{statusMsg}</p>
            {tokenPreview && (
              <p className="break-all font-mono text-xs">
                Dev reset token: <strong>{tokenPreview}</strong>{" "}
                <Link
                  to={`/reset-password?token=${encodeURIComponent(tokenPreview)}`}
                  className="underline"
                >
                  Continue to Reset →
                </Link>
              </p>
            )}
          </div>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="fp-email">Account Email</Label>
            <Input id="fp-email" type="email" {...register("email")} />
            {errors.email && <p className="text-xs text-brand-danger">{errors.email.message}</p>}
          </div>
          <Button type="submit" className="w-full" disabled={isSubmitting}>
            {isSubmitting ? "Submitting..." : "Request Reset Token"}
          </Button>
        </form>
      </Card>
    </div>
  );
}
