import { afterEach, describe, expect, it, vi } from "vitest";

import { listDocuments, sha256Hex } from "@/lib/documents/client";

describe("documents client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("hashes files with SHA-256 hex", async () => {
    const file = {
      name: "hello.pdf",
      arrayBuffer: async () => new TextEncoder().encode("hello").buffer,
    } as unknown as File;

    await expect(sha256Hex(file)).resolves.toBe(
      "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
    );
  });

  it("builds a filtered workspace URL without CSRF for GET", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await listDocuments("ws-1", { status: "ready", limit: 50 });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/workspaces/ws-1/documents?status=ready&limit=50");
    expect(init.method ?? "GET").toBe("GET");
    expect((init.headers as Record<string, string>)["x-csrf-token"]).toBeUndefined();
  });
});
