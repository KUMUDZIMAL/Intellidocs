"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Download, FileText, Loader2, RefreshCcw, ScanText } from "lucide-react";
import { toast } from "sonner";

import { Badge, type BadgeProps } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { me } from "@/lib/auth/client";
import {
  downloadDocument,
  formatBytes,
  getDocument,
  getDocumentPages,
  reprocessDocument,
  type DocumentPages,
  type DocumentStatus,
  type DocumentSummary,
} from "@/lib/documents/client";

const STATUS_VARIANT: Record<DocumentStatus, BadgeProps["variant"]> = {
  pending_upload: "muted",
  queued: "secondary",
  parsing: "warning",
  parsed: "secondary",
  embedding: "warning",
  ready: "success",
  failed: "destructive",
};

const STATUS_LABEL: Record<DocumentStatus, string> = {
  pending_upload: "Pending upload",
  queued: "Queued",
  parsing: "Parsing",
  parsed: "Parsed",
  embedding: "Embedding",
  ready: "Ready",
  failed: "Failed",
};

export function DocumentDetail({ documentId }: { documentId: string }) {
  const [document, setDocument] = useState<DocumentSummary | null>(null);
  const [pages, setPages] = useState<DocumentPages | null>(null);
  const [canManage, setCanManage] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [doc, pageData] = await Promise.all([
        getDocument(documentId),
        getDocumentPages(documentId),
      ]);
      setDocument(doc);
      setPages(pageData);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not load the document");
    } finally {
      setLoading(false);
    }
  }, [documentId]);

  useEffect(() => {
    void load();
    me()
      .then((profile) => {
        const mine = profile.memberships.find(
          (membership) => membership.org_id === profile.active_org_id,
        );
        setCanManage(mine?.role === "owner" || mine?.role === "admin");
      })
      .catch(() => undefined);
  }, [load]);

  useEffect(() => {
    if (!document || !["queued", "parsing"].includes(document.status)) return;
    const timer = window.setInterval(() => void load(), 3000);
    return () => window.clearInterval(timer);
  }, [document, load]);

  async function onReprocess() {
    setBusy(true);
    try {
      await reprocessDocument(documentId);
      toast.success("Reprocessing queued");
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Reprocess failed");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (!document) {
    return (
      <div className="space-y-4">
        <Button asChild variant="ghost" size="sm">
          <Link href="/documents">
            <ArrowLeft className="size-4" />
            Back to documents
          </Link>
        </Button>
        <p className="text-sm text-muted-foreground">Document not found.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <Button asChild variant="ghost" size="sm" className="-ml-2">
            <Link href="/documents">
              <ArrowLeft className="size-4" />
              Back to documents
            </Link>
          </Button>
          <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight">
            <FileText className="size-5 text-muted-foreground" />
            {document.title}
          </h1>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => void downloadDocument(document.id)}>
            <Download className="size-4" />
            Download
          </Button>
          {canManage ? (
            <Button size="sm" onClick={() => void onReprocess()} disabled={busy}>
              {busy ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <RefreshCcw className="size-4" />
              )}
              Reprocess
            </Button>
          ) : null}
        </div>
      </div>

      <Card>
        <CardContent className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <p className="text-xs uppercase tracking-wide text-muted-foreground">Status</p>
            <Badge variant={STATUS_VARIANT[document.status]} className="mt-1">
              {STATUS_LABEL[document.status]}
            </Badge>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-muted-foreground">Pages</p>
            <p className="mt-1 text-sm font-medium">{pages?.page_count ?? document.page_count}</p>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-muted-foreground">Chunks</p>
            <p className="mt-1 text-sm font-medium">{pages?.chunk_count ?? 0}</p>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-muted-foreground">Size</p>
            <p className="mt-1 text-sm font-medium">{formatBytes(document.size_bytes)}</p>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-muted-foreground">Extraction</p>
            <p className="mt-1 flex items-center gap-1 text-sm font-medium">
              <ScanText className="size-4 text-muted-foreground" />
              {pages?.ocr_used ? "OCR used" : "Text layer"}
            </p>
          </div>
        </CardContent>
      </Card>

      {document.status === "pending_upload" ? (
        <Card>
          <CardContent className="p-6 text-sm text-muted-foreground">
            This upload was never committed. Delete it and upload again.
          </CardContent>
        </Card>
      ) : null}

      {document.status === "failed" ? (
        <Card className="border-destructive/40">
          <CardContent className="p-6 text-sm text-destructive">
            Parsing failed. Use Reprocess, or download the file and check it is a valid PDF.
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Extracted text</CardTitle>
          <CardDescription>
            Page text extracted from the PDF, with OCR confidence where used. Chunks from these
            pages power your cited AI answers, searches and comparisons.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {!pages || pages.pages.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              {["queued", "parsing"].includes(document.status)
                ? "Parsing in progress…"
                : "No extracted pages yet."}
            </p>
          ) : (
            pages.pages.map((page) => (
              <details
                key={page.page_no}
                className="group rounded-lg border"
                open={page.page_no === 1}
              >
                <summary className="flex cursor-pointer items-center justify-between gap-3 px-4 py-3 text-sm font-medium">
                  <span>Page {page.page_no}</span>
                  <span className="flex items-center gap-2 text-xs text-muted-foreground">
                    {page.char_count} chars
                    {page.ocr_confidence !== null
                      ? ` · OCR ${Math.round(page.ocr_confidence * 100)}%`
                      : ""}
                  </span>
                </summary>
                <Separator />
                <div className="max-h-96 overflow-y-auto whitespace-pre-wrap px-4 py-3 text-sm leading-relaxed">
                  {page.text || "(no text)"}
                </div>
              </details>
            ))
          )}
        </CardContent>
      </Card>
    </div>
  );
}
