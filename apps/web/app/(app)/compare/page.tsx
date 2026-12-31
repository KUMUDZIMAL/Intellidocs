import type { Metadata } from "next";

import { ComparePanel } from "@/components/intelligence/compare-panel";
import { PageHeader } from "@/components/layout/page-header";

export const metadata: Metadata = { title: "Compare Documents" };

export default function ComparePage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Compare Documents"
        description="Compare papers, reports or notes aspect-by-aspect — research problem, methodology, datasets, results, limitations or your own criteria — with verified quotes."
      />
      <ComparePanel />
    </div>
  );
}
