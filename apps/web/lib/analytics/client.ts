import { ApiError } from "@/lib/auth/client";

export type RetrievalStats = {
  days: number;
  searches: number;
  zero_result_searches: number;
  avg_results: number;
  avg_dense_hits: number;
  avg_bm25_hits: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  reranked_rate: number;
};

export async function getRetrievalStats(orgId: string, days = 7): Promise<RetrievalStats> {
  const response = await fetch(`/api/v1/organizations/${orgId}/retrieval/stats?days=${days}`, {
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
  return (await response.json()) as RetrievalStats;
}
