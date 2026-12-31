import type { Metadata } from "next";

import { DocumentDetail } from "@/components/documents/document-detail";

export const metadata: Metadata = { title: "Document" };

export default async function DocumentDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <DocumentDetail documentId={id} />;
}
