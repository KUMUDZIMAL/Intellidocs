"use client";

import { useCallback, useEffect, useState } from "react";
import { BarChart3, Loader2 } from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/layout/empty-state";
import { StatCard } from "@/components/layout/stat-card";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { me } from "@/lib/auth/client";
import { getRetrievalStats, type RetrievalStats } from "@/lib/analytics/client";

const RANGES = [1, 7, 30, 90];

export function RetrievalAnalytics() {
  const [orgId, setOrgId] = useState<string | null>(null);
  const [days, setDays] = useState(7);
  const [stats, setStats] = useState<RetrievalStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);

  useEffect(() => {
    let cancelled = false;
    me()
      .then((profile) => {
        if (!cancelled) setOrgId(profile.active_org_id);
      })
      .catch(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const load = useCallback(async () => {
    if (!orgId) return;
    setLoading(true);
    try {
      const data = await getRetrievalStats(orgId, days);
      setStats(data);
      setForbidden(false);
    } catch (error) {
      if (error instanceof Error && error.message.toLowerCase().includes("forbidden")) {
        setForbidden(true);
      } else {
        toast.error(error instanceof Error ? error.message : "Could not load analytics");
      }
    } finally {
      setLoading(false);
    }
  }, [orgId, days]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading && !stats) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-9 w-64" />
        <Skeleton className="h-28 w-full" />
      </div>
    );
  }

  if (forbidden) {
    return (
      <EmptyState
        icon={BarChart3}
        title="Owner or admin only"
        description="Retrieval analytics are restricted to organization owners and admins."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        {RANGES.map((range) => (
          <button
            key={range}
            type="button"
            onClick={() => setDays(range)}
            className={
              range === days
                ? "rounded-md bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground"
                : "rounded-md border px-3 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted"
            }
          >
            {range === 1 ? "24h" : `${range}d`}
          </button>
        ))}
        {loading ? <Loader2 className="size-4 animate-spin text-muted-foreground" /> : null}
        {stats ? (
          <Badge variant="muted" className="ml-auto">
            {stats.searches} searches
          </Badge>
        ) : null}
      </div>

      {stats && stats.searches === 0 ? (
        <EmptyState
          icon={BarChart3}
          title="No retrieval activity yet"
          description="Run a few searches and the metrics will appear here."
        />
      ) : null}

      {stats && stats.searches > 0 ? (
        <>
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Searches"
              value={String(stats.searches)}
              hint={`Last ${stats.days} day(s)`}
              icon={BarChart3}
            />
            <StatCard
              label="Avg results"
              value={stats.avg_results.toFixed(1)}
              hint={`dense ${stats.avg_dense_hits.toFixed(1)} · bm25 ${stats.avg_bm25_hits.toFixed(1)}`}
              icon={BarChart3}
            />
            <StatCard
              label="Latency p50"
              value={`${stats.p50_latency_ms.toFixed(0)} ms`}
              hint={`p95 ${stats.p95_latency_ms.toFixed(0)} ms`}
              icon={BarChart3}
            />
            <StatCard
              label="Zero-result rate"
              value={`${Math.round((stats.zero_result_searches / Math.max(stats.searches, 1)) * 100)}%`}
              hint={`of ${stats.searches} searches`}
              icon={BarChart3}
            />
          </section>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Reranking</CardTitle>
              <CardDescription>
                Share of searches where Cohere reranking was applied.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              <div className="flex justify-between text-sm">
                <span className="text-muted-foreground">Reranked</span>
                <span>{Math.round(stats.reranked_rate * 100)}%</span>
              </div>
              <Progress value={stats.reranked_rate * 100} />
              <p className="text-xs text-muted-foreground">
                Reranking requires <span className="font-mono">COHERE_API_KEY</span>; otherwise
                searches use RRF ordering.
              </p>
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
