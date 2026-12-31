import { ApiError, getCsrfToken } from "@/lib/auth/client";

export type Citation = {
  chunk_id: string | null;
  document_id: string | null;
  document_title: string | null;
  page_no: number | null;
  quote: string;
  verified: boolean;
  score: number | null;
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  created_at: string;
  token_usage: Record<string, unknown>;
  citations: Citation[];
};

export type ConversationSummary = {
  id: string;
  workspace_id: string;
  title: string;
  doc_scope: string[];
  created_at: string;
  updated_at: string;
};

export type ConversationDetail = ConversationSummary & {
  messages: ChatMessage[];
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
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function listConversations(workspaceId: string): Promise<ConversationSummary[]> {
  return api<ConversationSummary[]>(`/api/v1/workspaces/${workspaceId}/conversations`);
}

export function createConversation(
  workspaceId: string,
  documentIds: string[] = [],
): Promise<ConversationSummary> {
  return api<ConversationSummary>(`/api/v1/workspaces/${workspaceId}/conversations`, {
    method: "POST",
    body: JSON.stringify({ title: "New chat", document_ids: documentIds }),
  });
}

export function regenerateMessage(conversationId: string): Promise<{ message: ChatMessage }> {
  return api<{ message: ChatMessage }>(`/api/v1/conversations/${conversationId}/regenerate`, {
    method: "POST",
  });
}

export function getConversation(conversationId: string): Promise<ConversationDetail> {
  return api<ConversationDetail>(`/api/v1/conversations/${conversationId}`);
}

export function deleteConversation(conversationId: string): Promise<void> {
  return api<void>(`/api/v1/conversations/${conversationId}`, { method: "DELETE" });
}

export function postMessage(
  conversationId: string,
  content: string,
): Promise<{ message: ChatMessage }> {
  return api<{ message: ChatMessage }>(`/api/v1/conversations/${conversationId}/messages`, {
    method: "POST",
    body: JSON.stringify({ content }),
  });
}

export function chatSocketUrl(conversationId: string): string {
  const configured = process.env.NEXT_PUBLIC_WS_URL;
  if (configured) {
    return `${configured.replace(/\/$/, "")}/ws/chat/${conversationId}`;
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws/chat/${conversationId}`;
}

export type ChatEvent =
  | { type: "status"; node: string }
  | { type: "token"; text: string }
  | {
      type: "citations";
      citations: Citation[];
      grounding: number;
      verified: boolean;
      insufficient_evidence: boolean;
    }
  | { type: "done"; message: ChatMessage }
  | { type: "stopped" }
  | { type: "error"; detail: string };
