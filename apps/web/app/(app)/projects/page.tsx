import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { ProjectsPanel } from "@/components/projects/projects-panel";

export const metadata: Metadata = { title: "My Projects" };

export default function ProjectsPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="My Projects"
        description="Purpose-based workspaces for your papers, assignments, literature reviews and study material."
      />
      <ProjectsPanel />
    </div>
  );
}
