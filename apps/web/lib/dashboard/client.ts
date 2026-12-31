import { ApiError } from "@/lib/auth/client";

export type DashboardStats = {
  projects: number;
  documents: number;
  ready_documents: number;
  processing_documents: number;
  conversations: number;
  comparisons: number;
  extractions: number;
  reports: number;
  searches: number;
};

export type DashboardProject = {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
  document_count: number;
  ready_count: number;
  conversation_count: number;
  comparison_count: number;
  report_count: number;
};

export type DashboardDocument = {
  id: string;
  title: string;
  workspace_id: string;
  workspace_name: string;
  status: string;
  updated_at: string;
};

export type DashboardConversation = {
  id: string;
  title: string;
  workspace_id: string;
  workspace_name: string;
  updated_at: string;
};

export type DashboardComparison = {
  id: string;
  workspace_id: string | null;
  workspace_name: string;
  aspects: string[];
  status: string;
  created_at: string;
};

export type DashboardReport = {
  id: string;
  title: string | null;
  kind: string;
  workspace_id: string | null;
  workspace_name: string;
  status: string;
  created_at: string;
};

export type DashboardSearch = {
  id: string;
  query: string;
  workspace_id: string;
  workspace_name: string;
  result_count: number;
  created_at: string;
};

export type DashboardOverview = {
  stats: DashboardStats;
  projects: DashboardProject[];
  recent_documents: DashboardDocument[];
  recent_conversations: DashboardConversation[];
  recent_comparisons: DashboardComparison[];
  recent_reports: DashboardReport[];
  recent_searches: DashboardSearch[];
};

export async function getDashboard(): Promise<DashboardOverview> {
  const response = await fetch("/api/v1/dashboard", { credentials: "include" });
  if (!response.ok) {
    let problem = {};
    try {
      problem = await response.json();
    } catch {
      problem = { title: response.statusText };
    }
    throw new ApiError(response.status, problem);
  }
  return (await response.json()) as DashboardOverview;
}
