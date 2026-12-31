import { ApiError, getCsrfToken } from "@/lib/auth/client";

export type SearchHit = {
  chunk_id: string;
  document_id: string;
  document_title: string;
  version_id: string;
  page_start: number;
  page_end: number;
  section: string | null;
  text: string;
  score: number;
  dense_score: number | null;
  bm25_score: number | null;
  rerank_score: number | null;
};

export type SearchAnswerCitation = {
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_no: number | null;
  quote: string;
  verified: boolean;
};

export type SearchResponse = {
  query: string;
  rewritten_query: string;
  results: SearchHit[];
  dense_hits: number;
  bm25_hits: number;
  reranked: boolean;
  timings_ms: Record<string, number>;
  answer: string | null;
  answer_mode: string | null;
  answer_verified: boolean | null;
  grounding: number | null;
  answer_citations: SearchAnswerCitation[];
};

export type SearchHistoryItem = {
  id: string;
  query: string;
  rewritten_query: string;
  result_count: number;
  dense_hits: number;
  bm25_hits: number;
  latency_ms: number;
  reranked: boolean;
  created_at: string;
};

export async function searchWorkspace(
  workspaceId: string,
  query: string,
  documentIds?: string[],
): Promise<SearchResponse> {
  const csrf = getCsrfToken();
  const response = await fetch(`/api/v1/workspaces/${workspaceId}/search`, {
    method: "POST",
    credentials: "include",
    headers: {
      "content-type": "application/json",
      ...(csrf ? { "x-csrf-token": csrf } : {}),
    },
    body: JSON.stringify({
      query,
      include_answer: true,
      filters: documentIds && documentIds.length > 0 ? { document_ids: documentIds } : null,
    }),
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
  return (await response.json()) as SearchResponse;
}

export async function getSearchHistory(
  workspaceId: string,
  limit = 12,
): Promise<SearchHistoryItem[]> {
  const response = await fetch(`/api/v1/workspaces/${workspaceId}/search/history?limit=${limit}`, {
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
  return (await response.json()) as SearchHistoryItem[];
}
