import { ApiError, getCsrfToken } from "@/lib/auth/client";

export type ReportKind = "answer" | "comparison" | "extraction";

export type ReportRecord = {
  id: string;
  workspace_id: string | null;
  title: string | null;
  kind: ReportKind;
  source_id: string | null;
  status: "queued" | "running" | "succeeded" | "failed";
  error: string | null;
  created_at: string;
  updated_at: string;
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

export function createReport(
  kind: ReportKind,
  sourceId: string,
  title?: string,
): Promise<ReportRecord> {
  return api<ReportRecord>("/api/v1/reports", {
    method: "POST",
    body: JSON.stringify({ kind, source_id: sourceId, title: title ?? null }),
  });
}

export function listReports(workspaceId?: string): Promise<ReportRecord[]> {
  const suffix = workspaceId ? `?workspace_id=${workspaceId}` : "";
  return api<ReportRecord[]>(`/api/v1/reports${suffix}`);
}

export function getReport(reportId: string): Promise<ReportRecord> {
  return api<ReportRecord>(`/api/v1/reports/${reportId}`);
}

export function getReportDownloadUrl(
  reportId: string,
): Promise<{ url: string; expires_in: number }> {
  return api<{ url: string; expires_in: number }>(`/api/v1/reports/${reportId}/download`);
}
