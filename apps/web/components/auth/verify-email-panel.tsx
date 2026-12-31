"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { verifyEmail } from "@/lib/auth/client";

export function VerifyEmailPanel() {
  const params = useSearchParams();
  const token = params.get("token");
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");
  const [message, setMessage] = useState<string>("");

  useEffect(() => {
    if (!token) {
      setState("error");
      setMessage("Missing verification token.");
      return;
    }
    let cancelled = false;
    verifyEmail(token)
      .then(() => {
        if (!cancelled) setState("ok");
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setState("error");
          setMessage(error instanceof Error ? error.message : "Verification failed");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  return (
    <div className="space-y-6 text-center">
      {state === "loading" ? (
        <Loader2 className="mx-auto size-8 animate-spin text-muted-foreground" />
      ) : null}
      {state === "ok" ? <CheckCircle2 className="mx-auto size-10 text-emerald-500" /> : null}
      {state === "error" ? <AlertTriangle className="mx-auto size-10 text-destructive" /> : null}
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">
          {state === "ok"
            ? "Email verified"
            : state === "error"
              ? "Verification failed"
              : "Verifying…"}
        </h1>
        <p className="text-sm text-muted-foreground">
          {state === "ok" ? "Your account is fully activated." : message || "One moment."}
        </p>
      </div>
      <Button asChild className="w-full">
        <Link href="/login">Continue to sign in</Link>
      </Button>
    </div>
  );
}
