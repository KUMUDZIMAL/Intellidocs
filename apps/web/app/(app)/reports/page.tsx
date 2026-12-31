import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { ReportsCenter } from "@/components/reports/reports-center";

export const metadata: Metadata = { title: "Reports" };

export default function ReportsPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports"
        description="Downloadable PDF reports built from verified answers, document comparisons and structured extractions."
      />
      <ReportsCenter />
    </div>
  );
}
