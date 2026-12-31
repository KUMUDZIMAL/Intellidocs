import type { Metadata } from "next";

import { RetrievalAnalytics } from "@/components/analytics/retrieval-analytics";
import { PageHeader } from "@/components/layout/page-header";

export const metadata: Metadata = { title: "Analytics" };

export default function AnalyticsPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Retrieval analytics"
        description="Search volume, latency and reranking telemetry for this organization."
      />
      <RetrievalAnalytics />
    </div>
  );
}
