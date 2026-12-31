"use client";

import { useCallback, useEffect, useState } from "react";
import { CreditCard, History, Loader2 } from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/layout/empty-state";
import { StatCard } from "@/components/layout/stat-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { me } from "@/lib/auth/client";
import {
  changePlan,
  getSubscription,
  getUsage,
  listAuditLogs,
  type AuditLogEntry,
  type SubscriptionInfo,
  type UsageSummary,
} from "@/lib/billing/client";
import { formatBytes } from "@/lib/documents/client";

const PLANS: Array<{ id: "free" | "team" | "business"; label: string; blurb: string }> = [
  { id: "free", label: "Free", blurb: "200 pages · 100k tokens · 2 GB" },
  { id: "team", label: "Team", blurb: "5,000 pages · 2M tokens · 50 GB" },
  { id: "business", label: "Business", blurb: "50,000 pages · 20M tokens · 500 GB" },
];

function percent(used: number, limit: number | null): number {
  if (!limit || limit <= 0) return 0;
  return Math.min(100, Math.round((used / limit) * 100));
}

function Meter({
  label,
  used,
  limit,
  display,
}: {
  label: string;
  used: number;
  limit: number | null;
  display: string;
}) {
  return (
    <div className="space-y-1.5">
      <div className="flex justify-between text-sm">
        <span className="text-muted-foreground">{label}</span>
        <span>{display}</span>
      </div>
      <Progress value={percent(used, limit)} />
    </div>
  );
}

export function BillingPanel() {
  const [orgId, setOrgId] = useState<string | null>(null);
  const [role, setRole] = useState<"owner" | "admin" | "member">("member");
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [subscription, setSubscription] = useState<SubscriptionInfo | null>(null);
  const [audit, setAudit] = useState<AuditLogEntry[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);

  const refresh = useCallback(async (targetOrg: string) => {
    const [usageData, subscriptionData] = await Promise.all([
      getUsage(targetOrg),
      getSubscription(targetOrg),
    ]);
    setUsage(usageData);
    setSubscription(subscriptionData);
    try {
      setAudit(await listAuditLogs(targetOrg, 30));
    } catch {
      setAudit(null);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await me();
        if (cancelled) return;
        setOrgId(profile.active_org_id);
        const mine = profile.memberships.find(
          (membership) => membership.org_id === profile.active_org_id,
        );
        if (mine) setRole(mine.role);
        await refresh(profile.active_org_id);
      } catch (error) {
        if (!cancelled) {
          toast.error(error instanceof Error ? error.message : "Could not load billing");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [refresh]);

  async function switchPlan(plan: "free" | "team" | "business") {
    if (!orgId || !subscription) return;
    setBusy(plan);
    try {
      await changePlan(orgId, plan);
      toast.success(`Plan changed to ${plan}`);
      await refresh(orgId);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Plan change failed");
    } finally {
      setBusy(null);
    }
  }

  if (loading) {
    return <Skeleton className="h-64 w-full" />;
  }
  if (!orgId || !usage || !subscription) {
    return (
      <EmptyState
        icon={CreditCard}
        title="Billing unavailable"
        description="Could not load usage for the active organization."
      />
    );
  }

  const isOwner = role === "owner";

  return (
    <div className="space-y-6">
      <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Current plan</CardTitle>
            <CardDescription>
              Period {usage.period} · status {subscription.status}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex items-center gap-2">
              <Badge>{subscription.plan}</Badge>
              {subscription.can_change_plan ? (
                <span className="text-xs text-muted-foreground">
                  {isOwner
                    ? "Switch plans below (development flow — Stripe checkout arrives later)."
                    : "Only the organization owner can change plans."}
                </span>
              ) : (
                <span className="text-xs text-muted-foreground">
                  Manage the subscription through the billing provider.
                </span>
              )}
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              {PLANS.map((plan) => (
                <div
                  key={plan.id}
                  className={
                    plan.id === subscription.plan
                      ? "rounded-lg border-2 border-primary p-3"
                      : "rounded-lg border p-3"
                  }
                >
                  <p className="font-medium">{plan.label}</p>
                  <p className="mt-1 text-xs text-muted-foreground">{plan.blurb}</p>
                  <Button
                    size="sm"
                    className="mt-3 w-full"
                    variant={plan.id === subscription.plan ? "secondary" : "outline"}
                    disabled={
                      !isOwner ||
                      !subscription.can_change_plan ||
                      plan.id === subscription.plan ||
                      busy !== null
                    }
                    onClick={() => void switchPlan(plan.id)}
                  >
                    {busy === plan.id ? <Loader2 className="size-4 animate-spin" /> : null}
                    {plan.id === subscription.plan ? "Current" : "Switch"}
                  </Button>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Payment method</CardTitle>
            <CardDescription>Stripe-backed checkout arrives later.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <p className="flex items-center gap-2 text-muted-foreground">
              <CreditCard className="size-4" />
              No card on file
            </p>
            <Badge variant="muted">Test mode only</Badge>
          </CardContent>
        </Card>
      </div>

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Pages"
          value={`${usage.pages_used} / ${usage.pages_limit ?? "∞"}`}
          hint="Parsed this period"
          icon={CreditCard}
        />
        <StatCard
          label="LLM tokens"
          value={`${usage.tokens_used.toLocaleString()} / ${
            usage.tokens_limit ? usage.tokens_limit.toLocaleString() : "∞"
          }`}
          hint={`Embeddings: ${usage.embedding_tokens_used.toLocaleString()}`}
          icon={CreditCard}
        />
        <StatCard
          label="Queries"
          value={usage.queries_used.toLocaleString()}
          hint={usage.queries_limit ? `of ${usage.queries_limit.toLocaleString()}` : "No cap"}
          icon={CreditCard}
        />
        <StatCard
          label="Storage"
          value={formatBytes(usage.storage_used_bytes)}
          hint={
            usage.storage_limit_bytes ? `of ${formatBytes(usage.storage_limit_bytes)}` : "No cap"
          }
          icon={CreditCard}
        />
      </section>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Usage this period</CardTitle>
          <CardDescription>
            Counters reset monthly. Embedding tokens include indexing and query embeddings.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-5 sm:grid-cols-2">
          <Meter
            label="Pages"
            used={usage.pages_used}
            limit={usage.pages_limit}
            display={`${usage.pages_used} / ${usage.pages_limit ?? "∞"}`}
          />
          <Meter
            label="LLM tokens"
            used={usage.tokens_used}
            limit={usage.tokens_limit}
            display={`${usage.tokens_used.toLocaleString()} / ${
              usage.tokens_limit ? usage.tokens_limit.toLocaleString() : "∞"
            }`}
          />
          <Meter
            label="Storage"
            used={usage.storage_used_bytes}
            limit={usage.storage_limit_bytes}
            display={`${formatBytes(usage.storage_used_bytes)} / ${
              usage.storage_limit_bytes ? formatBytes(usage.storage_limit_bytes) : "∞"
            }`}
          />
          <Meter
            label="Queries"
            used={usage.queries_used}
            limit={usage.queries_limit}
            display={`${usage.queries_used} / ${usage.queries_limit ?? "∞"}`}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Audit log</CardTitle>
          <CardDescription>Recent activity for owners and admins.</CardDescription>
        </CardHeader>
        <CardContent>
          {audit === null ? (
            <p className="text-sm text-muted-foreground">
              Audit history is restricted to owners and admins.
            </p>
          ) : audit.length === 0 ? (
            <EmptyState
              icon={History}
              title="No audit entries"
              description="Actions like sign-ins, uploads and plan changes appear here."
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>When</TableHead>
                  <TableHead>Action</TableHead>
                  <TableHead>Target</TableHead>
                  <TableHead>Actor</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {audit.map((entry) => (
                  <TableRow key={entry.id}>
                    <TableCell className="whitespace-nowrap text-muted-foreground">
                      {new Date(entry.created_at).toLocaleString()}
                    </TableCell>
                    <TableCell className="font-mono text-xs">{entry.action}</TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {entry.target_type ? `${entry.target_type} ${entry.target_id ?? ""}` : "—"}
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {entry.actor_id ? entry.actor_id.slice(0, 8) : "system"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
