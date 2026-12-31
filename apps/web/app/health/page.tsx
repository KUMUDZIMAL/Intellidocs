import type { Metadata } from "next";
import { AlertTriangle, CheckCircle2 } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export const metadata: Metadata = { title: "System health" };
export const dynamic = "force-dynamic";

type HealthPayload = {
  status?: string;
  version?: string;
  env?: string;
  dependencies?: Record<string, string>;
};

type ProbeResult =
  | { ok: true; status: number; payload: HealthPayload }
  | { ok: false; status: number; error: string };

async function probe(): Promise<ProbeResult> {
  const base = process.env.API_INTERNAL_URL ?? "http://localhost:8000";
  try {
    const response = await fetch(`${base}/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    if (!response.ok) {
      return { ok: false, status: response.status, error: `API returned ${response.status}` };
    }
    return { ok: true, status: response.status, payload: (await response.json()) as HealthPayload };
  } catch (error) {
    return { ok: false, status: 0, error: error instanceof Error ? error.message : String(error) };
  }
}

export default async function HealthPage() {
  const result = await probe();

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-3xl flex-col gap-6 px-6 py-16">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight">System health</h1>
        <p className="mt-2 text-muted-foreground">
          Server-side probe of the FastAPI service. Database and Redis are checked live by the API;
          object storage is verified when you upload.
        </p>
      </div>

      <Card>
        <CardHeader className="flex-row items-center gap-3 space-y-0">
          {result.ok ? (
            <CheckCircle2 className="size-6 text-emerald-500" />
          ) : (
            <AlertTriangle className="size-6 text-destructive" />
          )}
          <div>
            <CardTitle>{result.ok ? "API reachable" : "API unreachable"}</CardTitle>
            <CardDescription>{result.ok ? `HTTP ${result.status}` : result.error}</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          {result.ok ? (
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-muted-foreground">Status</dt>
                <dd className="font-mono">{result.payload.status ?? "n/a"}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Version</dt>
                <dd className="font-mono">{result.payload.version ?? "n/a"}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Environment</dt>
                <dd className="font-mono">{result.payload.env ?? "n/a"}</dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-muted-foreground">Dependencies</dt>
                <dd className="mt-1 flex flex-wrap gap-2">
                  {Object.entries(result.payload.dependencies ?? {}).map(([name, value]) => (
                    <span
                      key={name}
                      className="rounded-md border bg-muted px-2 py-1 font-mono text-xs"
                    >
                      {name}: {value}
                    </span>
                  ))}
                </dd>
              </div>
            </dl>
          ) : (
            <p className="text-sm text-muted-foreground">
              Start the stack with <span className="font-mono">docker compose up -d</span> and
              reload. Ensure <span className="font-mono">API_INTERNAL_URL</span> points at the API
              service.
            </p>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
