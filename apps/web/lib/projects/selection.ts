import type { Workspace } from "@/lib/organizations/client";

const STORAGE_KEY = "intellidocs.active-project";

export function rememberActiveProject(workspaceId: string | null | undefined): void {
  if (typeof window === "undefined" || !workspaceId) return;
  try {
    window.localStorage.setItem(STORAGE_KEY, workspaceId);
  } catch {
    // storage can be unavailable in private browsing; selection still works per page
  }
}

export function getUrlProjectParam(): string | undefined {
  if (typeof window === "undefined") return undefined;
  return new URLSearchParams(window.location.search).get("project") || undefined;
}

export function recallActiveProject(): string | undefined {
  if (typeof window === "undefined") return undefined;
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored) return stored;
  } catch {
    // ignore storage errors
  }
  return getUrlProjectParam();
}

/** explicit prop > ?project= URL param > last active project > first project. */
export function resolveProjectSelection(
  workspaces: Workspace[],
  explicitProjectId?: string,
): string | null {
  const requested = explicitProjectId ?? getUrlProjectParam() ?? recallActiveProject();
  if (requested) {
    const match = workspaces.find((workspace) => workspace.id === requested);
    if (match) {
      rememberActiveProject(match.id);
      return match.id;
    }
  }
  const first = workspaces[0]?.id ?? null;
  if (first) rememberActiveProject(first);
  return first;
}
