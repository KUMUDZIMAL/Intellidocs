import { ApiError, getCsrfToken } from "@/lib/auth/client";

export type Organization = {
  id: string;
  name: string;
  slug: string;
  plan: string;
  created_at: string;
};

export type Workspace = {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
  document_count: number;
  ready_count: number;
  conversation_count: number;
  comparison_count: number;
  extraction_count: number;
  report_count: number;
};

export type Member = {
  user_id: string;
  email: string;
  name: string;
  role: "owner" | "admin" | "member";
  status: string;
  joined_at: string;
};

export type Invitation = {
  id: string;
  email: string;
  role: string;
  expires_at: string;
  accepted_at: string | null;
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
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function getOrganization(orgId: string): Promise<Organization> {
  return api<Organization>(`/api/v1/organizations/${orgId}`);
}

export function updateOrganization(orgId: string, name: string): Promise<Organization> {
  return api<Organization>(`/api/v1/organizations/${orgId}`, {
    method: "PATCH",
    body: JSON.stringify({ name }),
  });
}

export function listWorkspaces(orgId: string): Promise<Workspace[]> {
  return api<Workspace[]>(`/api/v1/organizations/${orgId}/workspaces`);
}

export function createWorkspace(
  orgId: string,
  name: string,
  description?: string,
): Promise<Workspace> {
  return api<Workspace>(`/api/v1/organizations/${orgId}/workspaces`, {
    method: "POST",
    body: JSON.stringify({ name, description: description || null }),
  });
}

export function updateWorkspace(
  orgId: string,
  workspaceId: string,
  payload: { name?: string; description?: string | null },
): Promise<Workspace> {
  return api<Workspace>(`/api/v1/organizations/${orgId}/workspaces/${workspaceId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function listMembers(orgId: string): Promise<Member[]> {
  return api<Member[]>(`/api/v1/organizations/${orgId}/members`);
}

export function updateMemberRole(
  orgId: string,
  userId: string,
  role: "admin" | "member",
): Promise<Member> {
  return api<Member>(`/api/v1/organizations/${orgId}/members/${userId}`, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  });
}

export function removeMember(orgId: string, userId: string): Promise<void> {
  return api<void>(`/api/v1/organizations/${orgId}/members/${userId}`, {
    method: "DELETE",
  });
}

export function listInvitations(orgId: string): Promise<Invitation[]> {
  return api<Invitation[]>(`/api/v1/organizations/${orgId}/invitations`);
}

export function inviteMember(
  orgId: string,
  email: string,
  role: "admin" | "member" = "member",
): Promise<Invitation> {
  return api<Invitation>(`/api/v1/organizations/${orgId}/invitations`, {
    method: "POST",
    body: JSON.stringify({ email, role }),
  });
}

export function revokeInvitation(orgId: string, invitationId: string): Promise<void> {
  return api<void>(`/api/v1/organizations/${orgId}/invitations/${invitationId}`, {
    method: "DELETE",
  });
}

export function acceptInvitation(token: string): Promise<{ ok: boolean; message?: string }> {
  return api<{ ok: boolean; message?: string }>("/api/v1/invitations/accept", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}
