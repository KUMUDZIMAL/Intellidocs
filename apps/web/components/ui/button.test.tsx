import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Button } from "@/components/ui/button";

describe("Button", () => {
  it("renders its label and is accessible by role", () => {
    render(<Button>Upload</Button>);

    expect(screen.getByRole("button", { name: "Upload" })).toBeInTheDocument();
  });

  it("applies destructive styling for the destructive variant", () => {
    render(<Button variant="destructive">Delete</Button>);

    expect(screen.getByRole("button", { name: "Delete" })).toHaveClass("bg-destructive");
  });

  it("is disabled when the disabled prop is set", () => {
    render(<Button disabled>Upload</Button>);

    expect(screen.getByRole("button", { name: "Upload" })).toBeDisabled();
  });
});
