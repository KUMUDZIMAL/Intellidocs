import { ApiError, getCsrfToken } from "@/lib/auth/client";

export type DocumentStatus =
  | "pending_upload"
  | "queued"
  | "parsing"
  | "parsed"
  | "embedding"
  | "ready"
  | "failed";

export type DocumentSummary = {
  id: string;
  workspace_id: string;
  title: string;
  status: DocumentStatus;
  doc_type: string;
  tags: string[];
  page_count: number;
  size_bytes: number;
  created_at: string;
  updated_at: string;
};

export type DocumentList = {
  items: DocumentSummary[];
  total: number;
  limit: number;
  offset: number;
};

export type ParsedPage = {
  page_no: number;
  char_count: number;
  ocr_confidence: number | null;
  width: number | null;
  height: number | null;
  text: string;
};

export type DocumentPages = {
  document_id: string;
  page_count: number;
  chunk_count: number;
  ocr_used: boolean;
  pages: ParsedPage[];
};

export type StorageUsage = {
  used_bytes: number;
  limit_bytes: number;
  document_count: number;
};

export type UploadIntent = {
  document_id: string;
  version_id: string;
  upload_url: string;
  method: string;
  headers: Record<string, string>;
  expires_in: number;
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

export function listDocuments(
  workspaceId: string,
  params: { status?: DocumentStatus; q?: string; limit?: number; offset?: number } = {},
): Promise<DocumentList> {
  const query = new URLSearchParams();
  if (params.status) query.set("status", params.status);
  if (params.q) query.set("q", params.q);
  if (params.limit) query.set("limit", String(params.limit));
  if (params.offset) query.set("offset", String(params.offset));
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return api<DocumentList>(`/api/v1/workspaces/${workspaceId}/documents${suffix}`);
}

export function getStorageUsage(orgId: string): Promise<StorageUsage> {
  return api<StorageUsage>(`/api/v1/organizations/${orgId}/storage`);
}

export async function sha256Hex(file: File): Promise<string> {
  const buffer = await file.arrayBuffer();
  const digest = await crypto.subtle.digest("SHA-256", buffer);
  return Array.from(new Uint8Array(digest))
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("");
}

function putWithProgress(
  url: string,
  file: File,
  headers: Record<string, string>,
  onProgress?: (percent: number) => void,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    for (const [key, value] of Object.entries(headers)) {
      xhr.setRequestHeader(key, value);
    }
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) resolve();
      else reject(new Error(`Upload failed (HTTP ${xhr.status})`));
    };
    xhr.onerror = () => reject(new Error("Network error during upload"));
    xhr.send(file);
  });
}

export async function uploadDocument(
  workspaceId: string,
  file: File,
  onProgress?: (percent: number) => void,
): Promise<DocumentSummary> {
  const sha256 = await sha256Hex(file);
  const intent = await api<UploadIntent>(
    `/api/v1/workspaces/${workspaceId}/documents/upload-intent`,
    {
      method: "POST",
      body: JSON.stringify({
        filename: file.name,
        content_type: "application/pdf",
        size_bytes: file.size,
        sha256,
      }),
    },
  );

  await putWithProgress(intent.upload_url, file, intent.headers, onProgress);

  return api<DocumentSummary>(`/api/v1/documents/${intent.document_id}/commit`, {
    method: "POST",
    body: JSON.stringify({ sha256 }),
  });
}

export function deleteDocument(documentId: string): Promise<void> {
  return api<void>(`/api/v1/documents/${documentId}`, { method: "DELETE" });
}

export function renameDocument(
  documentId: string,
  payload: { title?: string; tags?: string[]; doc_type?: string },
): Promise<DocumentSummary> {
  return api<DocumentSummary>(`/api/v1/documents/${documentId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function downloadDocument(documentId: string): Promise<void> {
  const data = await api<{ url: string }>(`/api/v1/documents/${documentId}/download-url`);
  window.open(data.url, "_blank", "noopener,noreferrer");
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB"];
  let value = bytes / 1024;
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return `${value.toFixed(value >= 10 ? 0 : 1)} ${units[index]}`;
}
export function getDocument(documentId: string): Promise<DocumentSummary> {
  return api<DocumentSummary>(`/api/v1/documents/${documentId}`);
}

export function getDocumentPages(documentId: string): Promise<DocumentPages> {
  return api<DocumentPages>(`/api/v1/documents/${documentId}/pages`);
}

export function reprocessDocument(documentId: string): Promise<DocumentSummary> {
  return api<DocumentSummary>(`/api/v1/documents/${documentId}/reprocess`, {
    method: "POST",
  });
}
