import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, login } from "@/lib/auth/client";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

describe("auth client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("posts credentials to the versioned login endpoint", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        user: { id: "u1", email: "a@b.co", name: "A", status: "active", email_verified: true },
        organization: { id: "o1", name: "Org", slug: "org", plan: "free" },
        memberships: [],
        access_token: "token",
        expires_in: 900,
        csrf_token: "csrf",
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const session = await login("a@b.co", "secret");

    expect(session.access_token).toBe("token");
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/login");
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify({ email: "a@b.co", password: "secret" }));
  });

  it("maps RFC 7807 problem responses to ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(
          {
            title: "Invalid credentials",
            detail: "Email or password is incorrect",
            code: "not_authenticated",
          },
          401,
        ),
      ),
    );

    await expect(login("a@b.co", "wrong")).rejects.toMatchObject({
      name: "ApiError",
      status: 401,
      code: "not_authenticated",
      detail: "Email or password is incorrect",
    });
    await expect(login("a@b.co", "wrong")).rejects.toBeInstanceOf(ApiError);
  });
});
