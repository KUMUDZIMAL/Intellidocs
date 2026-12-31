import { ApiError, getCsrfToken } from "@/lib/auth/client";

export type UsageSummary = {
  period: string;
  plan: string;
  pages_used: number;
  pages_limit: number | null;
  tokens_used: number;
  embedding_tokens_used: number;
  tokens_limit: number | null;
  queries_used: number;
  queries_limit: number | null;
  rerank_calls_used: number;
  storage_used_bytes: number;
  storage_limit_bytes: number | null;
};

export type SubscriptionInfo = {
  plan: string;
  status: string;
  limits: Record<string, number>;
  current_period_end: string | null;
  can_change_plan: boolean;
};

export type AuditLogEntry = {
  id: string;
  actor_id: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  ip: string | null;
  meta: Record<string, unknown>;
  created_at: string;
};

async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const csrf = method === "GET" ? undefined : getCsrfToken();
  const response = await fetch(path, {
    ...init,
    headers: {
      ...(init.body ? { "content-type": "application/json" } : {}),
      ...(csrf ? { "x-csrf-token": csrf } : {}),
      ...(init.headers ?? {}),
    },
    credentials: "include",
  });
  if (!response.ok) {
    let problem = {};
    try {
      problem = await response.json();
    } catch {
      problem = { title: response.statusText };
    }
    throw new ApiError(response.status, problem);
  }
  return (await response.json()) as T;
}

export function getUsage(orgId: string): Promise<UsageSummary> {
  return api<UsageSummary>(`/api/v1/organizations/${orgId}/usage`);
}

export function getSubscription(orgId: string): Promise<SubscriptionInfo> {
  return api<SubscriptionInfo>(`/api/v1/organizations/${orgId}/subscription`);
}

export function changePlan(
  orgId: string,
  plan: "free" | "team" | "business",
): Promise<SubscriptionInfo> {
  return api<SubscriptionInfo>(`/api/v1/organizations/${orgId}/subscription/plan`, {
    method: "POST",
    body: JSON.stringify({ plan }),
  });
}

export function listAuditLogs(orgId: string, limit = 50): Promise<AuditLogEntry[]> {
  return api<AuditLogEntry[]>(`/api/v1/organizations/${orgId}/audit-logs?limit=${limit}`);
}
