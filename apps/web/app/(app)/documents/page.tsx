import type { Metadata } from "next";

import { DocumentLibrary } from "@/components/documents/document-library";
import { PageHeader } from "@/components/layout/page-header";

export const metadata: Metadata = { title: "Document Library" };

export default function DocumentsPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Document Library"
        description="Upload research papers, lecture notes, textbook chapters, assignments and project reports. Parsing, OCR and embeddings run automatically."
      />
      <DocumentLibrary />
    </div>
  );
}
