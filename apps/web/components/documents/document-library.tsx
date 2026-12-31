"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Download, FileText, Loader2, MoreHorizontal, Search, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/layout/empty-state";
import { UploadDialog } from "@/components/documents/upload-dialog";
import { Badge, type BadgeProps } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { me } from "@/lib/auth/client";
import {
  deleteDocument,
  downloadDocument,
  formatBytes,
  getStorageUsage,
  listDocuments,
  type DocumentStatus,
  type DocumentSummary,
  type StorageUsage,
} from "@/lib/documents/client";
import { listWorkspaces, type Workspace } from "@/lib/organizations/client";
import { rememberActiveProject, resolveProjectSelection } from "@/lib/projects/selection";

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

export function DocumentLibrary() {
  const [orgId, setOrgId] = useState<string | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState<string | null>(null);
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [usage, setUsage] = useState<StorageUsage | null>(null);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<DocumentStatus | "all">("all");
  const [uploadOpen, setUploadOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await me();
        if (cancelled) return;
        setOrgId(profile.active_org_id);
        const list = await listWorkspaces(profile.active_org_id);
        if (cancelled) return;
        setWorkspaces(list);
        const chosen = resolveProjectSelection(list);
        if (chosen) setWorkspaceId(chosen);
        else setLoading(false);
      } catch {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const refresh = useCallback(async () => {
    if (!workspaceId || !orgId) return;
    setLoading(true);
    try {
      const [docs, storage] = await Promise.all([
        listDocuments(workspaceId, {
          status: status === "all" ? undefined : status,
          q: search || undefined,
          limit: 100,
        }),
        getStorageUsage(orgId),
      ]);
      setDocuments(docs.items);
      setTotal(docs.total);
      setUsage(storage);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not load documents");
    } finally {
      setLoading(false);
    }
  }, [workspaceId, orgId, status, search]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  async function onDelete(document: DocumentSummary) {
    if (!window.confirm(`Delete "${document.title}"?`)) return;
    try {
      await deleteDocument(document.id);
      toast.success("Document deleted");
      await refresh();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Delete failed");
    }
  }

  async function onDownload(document: DocumentSummary) {
    try {
      await downloadDocument(document.id);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Download failed");
    }
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="flex flex-col gap-3 p-4 lg:flex-row lg:items-center">
          <select
            aria-label="Project"
            className="h-9 rounded-md border bg-background px-3 text-sm"
            value={workspaceId ?? ""}
            onChange={(event) => {
              setWorkspaceId(event.target.value);
              rememberActiveProject(event.target.value);
            }}
          >
            {workspaces.map((workspace) => (
              <option key={workspace.id} value={workspace.id}>
                {workspace.name}
              </option>
            ))}
          </select>

          <form
            className="relative w-full lg:max-w-xs"
            onSubmit={(event) => {
              event.preventDefault();
              setSearch(query.trim());
            }}
          >
            <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              placeholder="Search titles"
              className="pl-8"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </form>

          <select
            aria-label="Status filter"
            className="h-9 rounded-md border bg-background px-3 text-sm"
            value={status}
            onChange={(event) => setStatus(event.target.value as DocumentStatus | "all")}
          >
            <option value="all">All statuses</option>
            {Object.entries(STATUS_LABEL).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>

          <div className="ml-auto flex items-center gap-3">
            {usage ? (
              <div className="hidden w-48 sm:block">
                <div className="flex justify-between text-xs text-muted-foreground">
                  <span>Storage</span>
                  <span>
                    {formatBytes(usage.used_bytes)} / {formatBytes(usage.limit_bytes)}
                  </span>
                </div>
                <Progress
                  value={Math.min(100, (usage.used_bytes / Math.max(usage.limit_bytes, 1)) * 100)}
                  className="mt-1"
                />
              </div>
            ) : null}
            <Button size="sm" disabled={!workspaceId} onClick={() => setUploadOpen(true)}>
              <Upload className="size-4" />
              Upload study PDFs
            </Button>
          </div>
        </CardContent>
      </Card>

      {loading ? (
        <div className="space-y-2">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
        </div>
      ) : documents.length === 0 ? (
        <EmptyState
          icon={FileText}
          title={
            search || status !== "all" ? "No matching documents" : "This project's library is empty"
          }
          description={
            search || status !== "all"
              ? "Adjust the search or status filter."
              : "Upload a paper, lecture note or report to start indexing. Parsing and OCR run automatically."
          }
          action={
            <Button size="sm" onClick={() => setUploadOpen(true)} disabled={!workspaceId}>
              <Upload className="size-4" />
              Upload a PDF
            </Button>
          }
        />
      ) : (
        <Card>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Document</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Size</TableHead>
                <TableHead>Pages</TableHead>
                <TableHead>Uploaded</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {documents.map((document) => (
                <TableRow key={document.id}>
                  <TableCell>
                    <div className="flex items-center gap-2">
                      <FileText className="size-4 text-muted-foreground" />
                      <Link
                        href={`/documents/${document.id}`}
                        className="max-w-[22rem] truncate font-medium hover:underline"
                      >
                        {document.title}
                      </Link>
                    </div>
                  </TableCell>
                  <TableCell>
                    <Badge variant={STATUS_VARIANT[document.status] ?? "muted"}>
                      {STATUS_LABEL[document.status] ?? document.status}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-muted-foreground">
                    {formatBytes(document.size_bytes)}
                  </TableCell>
                  <TableCell className="text-muted-foreground">{document.page_count}</TableCell>
                  <TableCell className="text-muted-foreground">
                    {new Date(document.created_at).toLocaleDateString()}
                  </TableCell>
                  <TableCell className="text-right">
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button variant="ghost" size="icon" aria-label="Document actions">
                          <MoreHorizontal className="size-4" />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuItem onSelect={() => void onDownload(document)}>
                          <Download className="size-4" />
                          Download
                        </DropdownMenuItem>
                        <DropdownMenuItem
                          className="text-destructive"
                          onSelect={() => void onDelete(document)}
                        >
                          <Trash2 className="size-4" />
                          Delete
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <div className="flex items-center justify-between border-t px-4 py-2 text-xs text-muted-foreground">
            <span>
              {documents.length} of {total} documents
            </span>
            <span>Open a document to inspect extracted pages.</span>
          </div>
        </Card>
      )}

      <UploadDialog
        workspaceId={workspaceId}
        open={uploadOpen}
        onOpenChange={setUploadOpen}
        onUploaded={() => void refresh()}
      />

      <div className="flex items-center gap-2 text-xs text-muted-foreground">
        <Loader2 className="size-3" />
        Uploads are stored privately; downloads use short-lived presigned URLs.
      </div>
    </div>
  );
}
