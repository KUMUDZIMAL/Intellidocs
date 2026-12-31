import { describe, expect, it } from "vitest";

import { chatSocketUrl } from "@/lib/chat/client";

describe("chatSocketUrl", () => {
  it("defaults to a same-origin websocket URL", () => {
    expect(chatSocketUrl("abc-123")).toBe(`ws://${window.location.host}/ws/chat/abc-123`);
  });
});
