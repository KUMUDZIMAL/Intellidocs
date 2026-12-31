import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Badge } from "@/components/ui/badge";

describe("Badge", () => {
  it("renders success and warning variants with distinct classes", () => {
    render(
      <div>
        <Badge variant="success">Ready</Badge>
        <Badge variant="warning">Degraded</Badge>
      </div>,
    );

    expect(screen.getByText("Ready")).toHaveClass("text-emerald-700");
    expect(screen.getByText("Degraded")).toHaveClass("text-amber-700");
  });
});
