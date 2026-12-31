import type { Metadata } from "next";
import Link from "next/link";
import { Plus, Upload } from "lucide-react";

import { DashboardOverviewPanel } from "@/components/dashboard/dashboard-overview";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";

export const metadata: Metadata = { title: "Dashboard" };

export default function DashboardPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Study dashboard"
        description="Your projects, documents, AI conversations, comparisons and reports at a glance."
        actions={
          <>
            <Button asChild variant="outline" size="sm">
              <Link href="/documents">
                <Upload className="size-4" />
                Upload documents
              </Link>
            </Button>
            <Button asChild size="sm">
              <Link href="/projects">
                <Plus className="size-4" />
                New project
              </Link>
            </Button>
          </>
        }
      />
      <DashboardOverviewPanel />
    </div>
  );
}
