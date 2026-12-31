"use client";

import { useCallback, useEffect, useState } from "react";
import { Download, Loader2, ScanText, ShieldAlert } from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/layout/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { me } from "@/lib/auth/client";
import { listDocuments, type DocumentSummary } from "@/lib/documents/client";
import {
  createExtraction,
  DEFAULT_SCHEMA,
  EXTRACTION_PRESETS,
  extractionExportUrl,
  getExtraction,
  listExtractions,
  type ExtractionRecord,
} from "@/lib/intelligence/client";
import { listWorkspaces, type Workspace } from "@/lib/organizations/client";
import { rememberActiveProject, resolveProjectSelection } from "@/lib/projects/selection";
import { createReport } from "@/lib/reports/client";

function displayValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export function ExtractPanel() {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState<string | null>(null);
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [name, setName] = useState("Research paper metadata");
  const [schemaText, setSchemaText] = useState(JSON.stringify(DEFAULT_SCHEMA, null, 2));
  const [history, setHistory] = useState<ExtractionRecord[]>([]);
  const [active, setActive] = useState<ExtractionRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [pdfBusy, setPdfBusy] = useState(false);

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

  useEffect(() => {
    if (!workspaceId) return;
    setSelected([]);
    setActive(null);
    listDocuments(workspaceId, { limit: 100 })
      .then((result) => setDocuments(result.items))
      .catch(() => undefined);
    listExtractions(workspaceId)
      .then((rows) => setHistory(rows))
      .catch(() => setHistory([]));
  }, [workspaceId]);

  const refreshActive = useCallback(
    async (id: string) => {
      try {
        const record = await getExtraction(id);
        setActive(record);
        if (record.status === "queued" || record.status === "running") {
          window.setTimeout(() => void refreshActive(id), 2000);
        } else if (workspaceId) {
          setHistory(await listExtractions(workspaceId));
        }
      } catch {
        // keep current state
      }
    },
    [workspaceId],
  );

  async function submit() {
    if (!workspaceId || selected.length === 0) return;
    let schema: unknown;
    try {
      schema = JSON.parse(schemaText);
    } catch {
      toast.error("Schema is not valid JSON");
      return;
    }
    setCreating(true);
    try {
      const record = await createExtraction(workspaceId, {
        name: name.trim() || "Extraction",
        document_ids: selected,
        schema: schema as Record<string, unknown>,
      });
      setActive(record);
      setHistory((current) => [record, ...current]);
      void refreshActive(record.id);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not start extraction");
    } finally {
      setCreating(false);
    }
  }

  async function createPdfReport() {
    if (!active) return;
    setPdfBusy(true);
    try {
      await createReport("extraction", active.id, active.name);
      toast.success("PDF report queued. Track progress in Reports.");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not create the report");
    } finally {
      setPdfBusy(false);
    }
  }

  function toggle(id: string) {
    setSelected((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    );
  }

  function applyPreset(index: number) {
    const preset = EXTRACTION_PRESETS[index];
    if (!preset) return;
    setName(preset.name);
    setSchemaText(JSON.stringify(preset.schema, null, 2));
  }

  if (loading) {
    return <Skeleton className="h-64 w-full" />;
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
      <div className="space-y-4">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">New extraction</CardTitle>
            <CardDescription>
              Pick documents from this project and a schema — research metadata, methodology,
              datasets, findings or project requirements.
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
              }}
            >
              {workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>
                  {workspace.name}
                </option>
              ))}
            </select>
            <div className="max-h-40 space-y-1 overflow-y-auto rounded-md border p-2">
              {documents.length === 0 ? (
                <p className="text-xs text-muted-foreground">No documents in this project.</p>
              ) : (
                documents.map((document) => (
                  <label key={document.id} className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={selected.includes(document.id)}
                      onChange={() => toggle(document.id)}
                    />
                    <span className="truncate">{document.title}</span>
                  </label>
                ))
              )}
            </div>
            <div className="space-y-2">
              <Label htmlFor="extract-preset">Schema preset</Label>
              <select
                id="extract-preset"
                className="h-9 w-full rounded-md border bg-background px-3 text-sm"
                defaultValue="0"
                onChange={(event) => applyPreset(Number(event.target.value))}
              >
                {EXTRACTION_PRESETS.map((preset, index) => (
                  <option key={preset.label} value={index}>
                    {preset.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="extract-name">Name</Label>
              <Input
                id="extract-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="schema">JSON Schema (editable)</Label>
              <textarea
                id="schema"
                className="h-44 w-full rounded-md border bg-background p-2 font-mono text-xs"
                value={schemaText}
                onChange={(event) => setSchemaText(event.target.value)}
                spellCheck={false}
              />
            </div>
            <Button
              className="w-full"
              disabled={creating || selected.length === 0}
              onClick={() => void submit()}
            >
              {creating ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <ScanText className="size-4" />
              )}
              Extract from {selected.length} document(s)
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Recent extractions in this project</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1">
            {history.length === 0 ? (
              <p className="text-xs text-muted-foreground">No extractions yet.</p>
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
                  <span className="truncate">{record.name}</span>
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
              icon={ScanText}
              title="Extract structured study fields"
              description="Choose a schema preset or write your own JSON Schema; the model returns validated fields with source documents for each extracted value."
            />
          ) : active.status === "queued" || active.status === "running" ? (
            <div className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin" />
              Extracting structured data…
            </div>
          ) : active.status === "failed" ? (
            <div className="space-y-2 py-6 text-sm">
              <p className="flex items-center gap-2 font-medium text-destructive">
                <ShieldAlert className="size-4" />
                Extraction failed
              </p>
              <p className="text-muted-foreground">{active.error ?? "Unknown error"}</p>
            </div>
          ) : active.result ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-semibold">{active.name}</h3>
                <span className="ml-auto flex gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={pdfBusy}
                    onClick={() => void createPdfReport()}
                  >
                    <Download className="size-4" />
                    PDF report
                  </Button>
                  {(["csv", "xlsx", "json"] as const).map((format) => (
                    <Button key={format} asChild size="sm" variant="outline">
                      <a
                        href={extractionExportUrl(active.id, format)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        <Download className="size-4" />
                        {format.toUpperCase()}
                      </a>
                    </Button>
                  ))}
                </span>
              </div>
              {active.result.documents.map((document) => (
                <Card key={document.document_id}>
                  <CardHeader className="flex-row items-center justify-between space-y-0">
                    <CardTitle className="text-sm">{document.document_title}</CardTitle>
                    {document.error ? (
                      <Badge variant="destructive">{document.error}</Badge>
                    ) : (
                      <Badge variant="success">extracted</Badge>
                    )}
                  </CardHeader>
                  <CardContent>
                    {document.data ? (
                      <dl className="grid gap-2 sm:grid-cols-2">
                        {Object.entries(document.data).map(([key, value]) => (
                          <div key={key} className="rounded-md border px-3 py-2">
                            <dt className="text-xs text-muted-foreground">{key}</dt>
                            <dd className="whitespace-pre-wrap break-words text-sm">
                              {displayValue(value)}
                            </dd>
                          </div>
                        ))}
                      </dl>
                    ) : (
                      <p className="text-sm text-muted-foreground">
                        {document.error ?? "No data returned."}
                      </p>
                    )}
                  </CardContent>
                </Card>
              ))}
            </div>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
