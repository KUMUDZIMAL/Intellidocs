import type { Metadata } from "next";

import { ExtractPanel } from "@/components/intelligence/extract-panel";
import { PageHeader } from "@/components/layout/page-header";

export const metadata: Metadata = { title: "Information Extraction" };

export default function ExtractPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Information Extraction"
        description="Extract validated structured information from your study documents — research metadata, methodology, datasets, results, concepts, project requirements or a custom schema."
      />
      <ExtractPanel />
    </div>
  );
}
