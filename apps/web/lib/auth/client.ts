import type { AuthSession, MeResponse, ProblemDetail } from "@/lib/auth/types";

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;
  readonly detail?: string;

  constructor(status: number, problem: ProblemDetail) {
    super(problem.title ?? "Request failed");
    this.name = "ApiError";
    this.status = status;
    this.code = problem.code;
    this.detail = problem.detail ?? problem.errors?.[0]?.msg;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      "content-type": "application/json",
      ...(init.headers ?? {}),
    },
    credentials: "include",
  });

  if (!response.ok) {
    let problem: ProblemDetail = {};
    try {
      problem = (await response.json()) as ProblemDetail;
    } catch {
      problem = { title: response.statusText, status: response.status };
    }
    throw new ApiError(response.status, problem);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export type RegisterPayload = {
  email: string;
  password: string;
  name: string;
  org_name: string;
};

export function register(payload: RegisterPayload): Promise<AuthSession> {
  return request<AuthSession>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function login(email: string, password: string): Promise<AuthSession> {
  return request<AuthSession>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function refresh(): Promise<AuthSession> {
  return request<AuthSession>("/api/v1/auth/refresh", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export function me(): Promise<MeResponse> {
  return request<MeResponse>("/api/v1/auth/me");
}

export function requestPasswordReset(email: string): Promise<{ ok: boolean }> {
  return request<{ ok: boolean }>("/api/v1/auth/password-reset/request", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function confirmPasswordReset(token: string, newPassword: string): Promise<{ ok: boolean }> {
  return request<{ ok: boolean }>("/api/v1/auth/password-reset/confirm", {
    method: "POST",
    body: JSON.stringify({ token, new_password: newPassword }),
  });
}

export function verifyEmail(token: string): Promise<{ ok: boolean }> {
  return request<{ ok: boolean }>("/api/v1/auth/verify-email", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

export function switchOrganization(orgId: string): Promise<AuthSession> {
  const csrf = getCsrfToken();
  return request<AuthSession>("/api/v1/auth/switch-org", {
    method: "POST",
    headers: csrf ? { "x-csrf-token": csrf } : {},
    body: JSON.stringify({ org_id: orgId }),
  });
}

export function getCsrfToken(): string | undefined {
  return document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith("id_csrf="))
    ?.split("=")[1];
}

export async function logout(): Promise<void> {
  const csrf = getCsrfToken();
  await fetch("/api/v1/auth/logout", {
    method: "POST",
    credentials: "include",
    headers: csrf ? { "x-csrf-token": csrf } : {},
  });
}
