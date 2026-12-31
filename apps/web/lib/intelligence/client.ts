import { ApiError, getCsrfToken } from "@/lib/auth/client";

export type ExtractionDocument = {
  document_id: string;
  document_title: string;
  data: Record<string, unknown> | null;
  error: string | null;
  truncated?: boolean;
};

export type ExtractionRecord = {
  id: string;
  workspace_id: string | null;
  name: string;
  document_ids: string[];
  schema: Record<string, unknown>;
  result: { name?: string; documents: ExtractionDocument[] } | null;
  status: "queued" | "running" | "succeeded" | "failed";
  error: string | null;
  created_at: string;
  updated_at: string;
};

export type ComparisonValue = {
  document_id: string;
  document_title: string;
  value: string;
  quote: string;
  page: number | null;
  verified: boolean;
};

export type ComparisonRow = {
  aspect: string;
  values: ComparisonValue[];
};

export type ComparisonRecord = {
  id: string;
  workspace_id: string | null;
  document_ids: string[];
  aspects: string[];
  result: { summary: string; rows: ComparisonRow[] } | null;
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

export function createExtraction(
  workspaceId: string,
  payload: { name: string; document_ids: string[]; schema: Record<string, unknown> },
): Promise<ExtractionRecord> {
  return api<ExtractionRecord>(`/api/v1/workspaces/${workspaceId}/extractions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listExtractions(workspaceId?: string): Promise<ExtractionRecord[]> {
  const suffix = workspaceId ? `?workspace_id=${workspaceId}` : "";
  return api<ExtractionRecord[]>(`/api/v1/extractions${suffix}`);
}

export function getExtraction(id: string): Promise<ExtractionRecord> {
  return api<ExtractionRecord>(`/api/v1/extractions/${id}`);
}

export function extractionExportUrl(id: string, format: "csv" | "xlsx" | "json"): string {
  return `/api/v1/extractions/${id}/export?format=${format}`;
}

export function createComparison(
  workspaceId: string,
  payload: { document_ids: string[]; aspects: string[] },
): Promise<ComparisonRecord> {
  return api<ComparisonRecord>(`/api/v1/workspaces/${workspaceId}/comparisons`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listComparisons(workspaceId?: string): Promise<ComparisonRecord[]> {
  const suffix = workspaceId ? `?workspace_id=${workspaceId}` : "";
  return api<ComparisonRecord[]>(`/api/v1/comparisons${suffix}`);
}

export function getComparison(id: string): Promise<ComparisonRecord> {
  return api<ComparisonRecord>(`/api/v1/comparisons/${id}`);
}

export const DEFAULT_SCHEMA = {
  type: "object",
  properties: {
    title: { type: "string" },
    authors: { type: "string" },
    year: { type: "string" },
    research_problem: { type: "string" },
    methodology: { type: "string" },
    datasets: { type: "string" },
    evaluation_metrics: { type: "string" },
    results: { type: "string" },
    limitations: { type: "string" },
  },
  required: ["title"],
};

export const EXTRACTION_PRESETS: {
  label: string;
  name: string;
  schema: Record<string, unknown>;
}[] = [
  {
    label: "Research paper metadata",
    name: "Research paper metadata",
    schema: DEFAULT_SCHEMA,
  },
  {
    label: "Methodology & findings",
    name: "Methodology and findings",
    schema: {
      type: "object",
      properties: {
        research_problem: { type: "string" },
        methodology: { type: "string" },
        models_algorithms: { type: "string" },
        datasets: { type: "string" },
        evaluation_metrics: { type: "string" },
        key_findings: { type: "string" },
        limitations: { type: "string" },
      },
      required: ["research_problem", "methodology"],
    },
  },
  {
    label: "Key concepts & definitions",
    name: "Key concepts and definitions",
    schema: {
      type: "object",
      properties: {
        concept: { type: "string" },
        definition: { type: "string" },
        why_it_matters: { type: "string" },
        related_terms: { type: "string" },
      },
      required: ["concept", "definition"],
    },
  },
  {
    label: "Project requirements",
    name: "Project requirements",
    schema: {
      type: "object",
      properties: {
        project_title: { type: "string" },
        objective: { type: "string" },
        requirements: { type: "array", items: { type: "string" } },
        technologies: { type: "array", items: { type: "string" } },
        deliverables: { type: "array", items: { type: "string" } },
      },
      required: ["objective"],
    },
  },
];
