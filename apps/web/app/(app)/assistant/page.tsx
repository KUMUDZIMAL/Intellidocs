import type { Metadata } from "next";

import { ResearchAssistant } from "@/components/assistant/research-assistant";
import { PageHeader } from "@/components/layout/page-header";

export const metadata: Metadata = { title: "AI Research Assistant" };

export default function AssistantPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Research Assistant"
        description="Ask cited questions about your documents or search for exact evidence — across one paper or your whole project."
      />
      <ResearchAssistant />
    </div>
  );
}
