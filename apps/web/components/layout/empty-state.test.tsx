import { render, screen } from "@testing-library/react";
import { FileText } from "lucide-react";
import { describe, expect, it } from "vitest";

import { EmptyState } from "@/components/layout/empty-state";

describe("EmptyState", () => {
  it("shows the title and description", () => {
    render(
      <EmptyState icon={FileText} title="No documents" description="Upload a PDF to begin." />,
    );

    expect(screen.getByRole("heading", { name: "No documents" })).toBeInTheDocument();
    expect(screen.getByText("Upload a PDF to begin.")).toBeInTheDocument();
  });

  it("renders an action when supplied", () => {
    render(
      <EmptyState
        icon={FileText}
        title="No documents"
        description="Upload a PDF to begin."
        action={<button type="button">Upload</button>}
      />,
    );

    expect(screen.getByRole("button", { name: "Upload" })).toBeInTheDocument();
  });
});
