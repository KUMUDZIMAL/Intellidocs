"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { toast } from "sonner";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { acceptInvitation } from "@/lib/organizations/client";

export function AcceptInvitationPanel() {
  const params = useSearchParams();
  const token = params.get("token") ?? "";
  const [state, setState] = useState<"idle" | "loading" | "done" | "error">("idle");
  const [message, setMessage] = useState("");

  async function accept() {
    setState("loading");
    try {
      const result = await acceptInvitation(token);
      setMessage(result.message ?? "Invitation accepted");
      setState("done");
      toast.success("Invitation accepted");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Acceptance failed");
      setState("error");
    }
  }

  return (
    <div className="mx-auto max-w-md space-y-6 py-10 text-center">
      {state === "done" ? (
        <CheckCircle2 className="mx-auto size-10 text-emerald-500" />
      ) : state === "error" ? (
        <AlertCircle className="mx-auto size-10 text-destructive" />
      ) : null}

      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">Join the organization</h1>
        <p className="text-sm text-muted-foreground">
          Accepting adds you to the shared workspace with the invited role.
        </p>
      </div>

      {!token ? (
        <Alert variant="destructive">
          <AlertCircle className="size-4" />
          <AlertTitle>Missing token</AlertTitle>
          <AlertDescription>Open the link from your invitation email.</AlertDescription>
        </Alert>
      ) : null}

      {state === "error" ? (
        <Alert variant="destructive">
          <AlertCircle className="size-4" />
          <AlertTitle>Could not accept</AlertTitle>
          <AlertDescription>{message}</AlertDescription>
        </Alert>
      ) : null}

      {state === "done" ? (
        <>
          <p className="text-sm text-muted-foreground">{message}</p>
          <Button asChild className="w-full">
            <Link href="/dashboard">Go to dashboard</Link>
          </Button>
        </>
      ) : (
        <Button
          className="w-full"
          disabled={!token || state === "loading"}
          onClick={() => void accept()}
        >
          {state === "loading" ? <Loader2 className="size-4 animate-spin" /> : null}
          Accept invitation
        </Button>
      )}
    </div>
  );
}
