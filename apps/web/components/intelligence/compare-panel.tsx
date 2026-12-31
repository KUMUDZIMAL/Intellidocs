"use client";

import Link from "next/link";
import { type ChangeEvent, useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, GitCompareArrows, Loader2, ShieldAlert, Upload } from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/layout/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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
import { listDocuments, uploadDocument, type DocumentSummary } from "@/lib/documents/client";
import {
  createComparison,
  getComparison,
  listComparisons,
  type ComparisonRecord,
} from "@/lib/intelligence/client";
import { listWorkspaces, type Workspace } from "@/lib/organizations/client";
import { rememberActiveProject, resolveProjectSelection } from "@/lib/projects/selection";
import { createReport } from "@/lib/reports/client";

export function ComparePanel() {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState<string | null>(null);
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [aspects, setAspects] = useState(
    "Research problem, Methodology, Datasets, Results, Limitations, Future work",
  );
  const [history, setHistory] = useState<ComparisonRecord[]>([]);
  const [active, setActive] = useState<ComparisonRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [reportBusy, setReportBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadingLabel, setUploadingLabel] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await me();
        const list = await listWorkspaces(profile.active_org_id);
        if (cancelled) return;
        setWorkspaces(list);
        setWorkspaceId(resolveProjectSelection(list));
      } catch {
        // handled by empty state
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const refreshDocuments = useCallback(async (id: string) => {
    try {
      const result = await listDocuments(id, { limit: 100 });
      setDocuments(result.items);
      return result.items;
    } catch {
      return [];
    }
  }, []);

  useEffect(() => {
    if (!workspaceId) return;
    void refreshDocuments(workspaceId);
    listComparisons(workspaceId)
      .then((rows) => setHistory(rows))
      .catch(() => setHistory([]));
  }, [refreshDocuments, workspaceId]);

  const refreshActive = useCallback(
    async (id: string) => {
      try {
        const record = await getComparison(id);
        setActive(record);
        if (record.status === "queued" || record.status === "running") {
          window.setTimeout(() => void refreshActive(id), 2000);
        } else if (workspaceId) {
          setHistory(await listComparisons(workspaceId));
        }
      } catch {
        // keep current state
      }
    },
    [workspaceId],
  );

  async function submit() {
    if (!workspaceId || selected.length < 2) return;
    setCreating(true);
    try {
      const record = await createComparison(workspaceId, {
        document_ids: selected,
        aspects: aspects
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean),
      });
      setActive(record);
      setHistory((current) => [record, ...current]);
      void refreshActive(record.id);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not start comparison");
    } finally {
      setCreating(false);
    }
  }

  async function exportPdf() {
    if (!active) return;
    setReportBusy(true);
    try {
      await createReport("comparison", active.id);
      toast.success("PDF report queued. Track progress in Reports.");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not create the report");
    } finally {
      setReportBusy(false);
    }
  }

  async function handleUpload(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (!workspaceId || files.length === 0 || uploading) return;
    setUploading(true);
    try {
      for (const file of files) {
        if (file.type !== "application/pdf") {
          toast.error(`${file.name}: only PDF files can be uploaded`);
          continue;
        }
        setUploadingLabel(file.name);
        const uploaded = await uploadDocument(workspaceId, file);
        toast.success(`${file.name} uploaded — parsing and indexing…`);
        await refreshDocuments(workspaceId);

        let status = uploaded.status;
        const deadline = Date.now() + 180_000;
        while (Date.now() < deadline && status !== "ready" && status !== "failed") {
          await new Promise((resolve) => window.setTimeout(resolve, 2500));
          const items = await refreshDocuments(workspaceId);
          status = items.find((item) => item.id === uploaded.id)?.status ?? status;
        }
        if (status === "ready") {
          toast.success(`${file.name} is ready to compare`);
          setSelected((current) =>
            current.includes(uploaded.id) || current.length >= 5
              ? current
              : [...current, uploaded.id],
          );
        } else if (status === "failed") {
          toast.error(`${file.name} could not be processed`);
        } else {
          toast.message(`${file.name} is still processing — refresh in a moment`);
        }
      }
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Upload failed");
    } finally {
      setUploadingLabel(null);
      setUploading(false);
      await refreshDocuments(workspaceId);
    }
  }

  function toggle(id: string) {
    setSelected((current) =>
      current.includes(id)
        ? current.filter((item) => item !== id)
        : current.length >= 5
          ? current
          : [...current, id],
    );
  }

  if (loading) {
    return <Skeleton className="h-64 w-full" />;
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
      <div className="space-y-4">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">New comparison</CardTitle>
            <CardDescription>
              Pick 2–5 indexed documents from this project. Compare methods, datasets, results,
              limitations — or type your own criteria.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <select
              aria-label="Project"
              className="h-9 w-full rounded-md border bg-background px-3 text-sm"
              value={workspaceId ?? ""}
              onChange={(event) => {
                setWorkspaceId(event.target.value);
                rememberActiveProject(event.target.value);
                setSelected([]);
                setActive(null);
              }}
            >
              {workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>
                  {workspace.name}
                </option>
              ))}
            </select>
            <div className="max-h-48 space-y-1 overflow-y-auto rounded-md border p-2">
              {documents.length === 0 ? (
                <p className="text-xs text-muted-foreground">No documents in this project yet.</p>
              ) : (
                documents.map((document) => {
                  const ready = document.status === "ready";
                  return (
                    <label
                      key={document.id}
                      className={`flex items-center gap-2 text-sm ${ready ? "" : "opacity-60"}`}
                    >
                      <input
                        type="checkbox"
                        disabled={!ready}
                        checked={selected.includes(document.id)}
                        onChange={() => toggle(document.id)}
                      />
                      <span className="truncate">{document.title}</span>
                      {!ready ? (
                        <Badge variant="muted" className="ml-auto shrink-0">
                          {document.status}
                        </Badge>
                      ) : null}
                    </label>
                  );
                })
              )}
            </div>
            <input
              ref={fileInputRef}
              type="file"
              accept="application/pdf"
              multiple
              className="hidden"
              onChange={(event) => void handleUpload(event)}
            />
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="w-full"
              disabled={!workspaceId || uploading}
              onClick={() => fileInputRef.current?.click()}
            >
              {uploading ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Upload className="size-4" />
              )}
              {uploading ? `Uploading ${uploadingLabel ?? "document"}…` : "Upload document"}
            </Button>
            <div className="space-y-2">
              <Label htmlFor="aspects">Aspects / criteria (comma-separated)</Label>
              <Input
                id="aspects"
                value={aspects}
                onChange={(event) => setAspects(event.target.value)}
              />
            </div>
            <Button
              className="w-full"
              disabled={creating || selected.length < 2}
              onClick={() => void submit()}
            >
              {creating ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <GitCompareArrows className="size-4" />
              )}
              Compare {selected.length} documents
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Recent comparisons in this project</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1">
            {history.length === 0 ? (
              <p className="text-xs text-muted-foreground">No comparisons yet.</p>
            ) : (
              history.map((record) => (
                <button
                  key={record.id}
                  type="button"
                  onClick={() => {
                    setActive(record);
                    void refreshActive(record.id);
                  }}
                  className="flex w-full items-center justify-between rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted"
                >
                  <span className="truncate">
                    {record.document_ids.length} docs ·{" "}
                    {new Date(record.created_at).toLocaleString()}
                  </span>
                  <Badge variant={record.status === "succeeded" ? "success" : "muted"}>
                    {record.status}
                  </Badge>
                </button>
              ))
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardContent className="p-4">
          {!active ? (
            <EmptyState
              icon={GitCompareArrows}
              title="Choose documents to compare"
              description="Choose 2–5 documents and click Compare to get aspect-by-aspect values with verbatim quotes. Quotes are verified against the source chunks."
            />
          ) : active.status === "queued" || active.status === "running" ? (
            <div className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin" />
              Comparing documents…
            </div>
          ) : active.status === "failed" ? (
            <div className="space-y-2 py-6 text-sm">
              <p className="flex items-center gap-2 font-medium text-destructive">
                <ShieldAlert className="size-4" />
                Comparison failed
              </p>
              <p className="text-muted-foreground">{active.error ?? "Unknown error"}</p>
            </div>
          ) : active.result ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <p className="max-w-2xl text-sm">{active.result.summary}</p>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={reportBusy}
                  onClick={() => void exportPdf()}
                >
                  PDF report
                </Button>
              </div>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-40">Aspect</TableHead>
                    {active.document_ids.map((docId) => {
                      const match = active.result?.rows
                        .flatMap((row) => row.values)
                        .find((value) => value.document_id === docId);
                      return (
                        <TableHead key={docId}>{match?.document_title ?? "Document"}</TableHead>
                      );
                    })}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {active.result.rows.map((row) => (
                    <TableRow key={row.aspect}>
                      <TableCell className="align-top font-medium">{row.aspect}</TableCell>
                      {active.document_ids.map((docId) => (
                        <TableCell key={docId} className="align-top">
                          {row.values
                            .filter((value) => value.document_id === docId)
                            .map((value, index) => {
                              const rawValue = (value.value || "").trim();
                              const notMentioned =
                                !(value.quote || "").trim() &&
                                /^(not mentioned|not found|not stated|n\/a|none|-|—)$/i.test(
                                  rawValue,
                                );
                              return (
                                <div key={index} className="mb-2 space-y-1">
                                  <p
                                    className={`text-sm ${notMentioned ? "text-muted-foreground" : ""}`}
                                  >
                                    {value.value || "—"}
                                  </p>
                                  {value.quote ? (
                                    <p className="text-xs italic text-muted-foreground">
                                      “{value.quote}”
                                    </p>
                                  ) : null}
                                  <div className="flex items-center gap-2">
                                    {notMentioned ? (
                                      <Badge variant="muted">not mentioned</Badge>
                                    ) : value.verified ? (
                                      <Badge variant="success">
                                        <CheckCircle2 className="mr-1 size-3" />
                                        verified
                                      </Badge>
                                    ) : (
                                      <Badge variant="destructive">
                                        <ShieldAlert className="mr-1 size-3" />
                                        unverified
                                      </Badge>
                                    )}
                                    {value.page ? (
                                      <span className="text-xs text-muted-foreground">
                                        p.{value.page}
                                      </span>
                                    ) : null}
                                    {notMentioned ? null : (
                                      <Link
                                        href={`/documents/${docId}`}
                                        className="text-xs text-primary hover:underline"
                                      >
                                        Open
                                      </Link>
                                    )}
                                  </div>
                                </div>
                              );
                            })}
                        </TableCell>
                      ))}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
