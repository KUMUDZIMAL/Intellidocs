"use client";

import { useCallback, useEffect, useState } from "react";
import { BookOpen, Download, Loader2, RefreshCcw } from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/layout/empty-state";
import { Badge, type BadgeProps } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import { listWorkspaces, type Workspace } from "@/lib/organizations/client";
import {
  getUrlProjectParam,
  recallActiveProject,
  rememberActiveProject,
} from "@/lib/projects/selection";
import { getReportDownloadUrl, listReports, type ReportRecord } from "@/lib/reports/client";

const KIND_LABEL: Record<string, string> = {
  answer: "AI Answer",
  comparison: "Comparison",
  extraction: "Extraction",
};

function statusVariant(status: string): BadgeProps["variant"] {
  if (status === "succeeded") return "success";
  if (status === "failed") return "destructive";
  if (status === "running") return "warning";
  return "muted";
}

export function ReportsCenter() {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [reports, setReports] = useState<ReportRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [initialising, setInitialising] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await me();
        const list = await listWorkspaces(profile.active_org_id);
        if (cancelled) return;
        setWorkspaces(list);
        const preferred = getUrlProjectParam() ?? recallActiveProject();
        if (preferred && list.some((item) => item.id === preferred)) {
          setWorkspaceId(preferred);
          rememberActiveProject(preferred);
        }
      } catch {
        // still allow loading org-wide reports
      } finally {
        if (!cancelled) setInitialising(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const load = useCallback(async () => {
    try {
      const rows = await listReports(workspaceId || undefined);
      setReports(rows);
      return rows;
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not load reports");
      return [];
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    if (initialising) return;
    let timer: number | undefined;
    let cancelled = false;
    const tick = async () => {
      const rows = await load();
      if (cancelled) return;
      if (rows.some((row) => row.status === "queued" || row.status === "running")) {
        timer = window.setTimeout(() => void tick(), 3000);
      }
    };
    void tick();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [initialising, load]);

  async function download(report: ReportRecord) {
    setBusy(report.id);
    try {
      const { url } = await getReportDownloadUrl(report.id);
      window.open(url, "_blank", "noopener,noreferrer");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Download failed");
    } finally {
      setBusy(null);
    }
  }

  if (loading && initialising) {
    return <Skeleton className="h-48 w-full" />;
  }

  const workspaceNames = Object.fromEntries(workspaces.map((item) => [item.id, item.name]));

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="flex flex-wrap items-center gap-3 p-4">
          <select
            aria-label="Project filter"
            className="h-9 rounded-md border bg-background px-3 text-sm"
            value={workspaceId}
            onChange={(event) => {
              setLoading(true);
              setWorkspaceId(event.target.value);
              if (event.target.value) rememberActiveProject(event.target.value);
            }}
          >
            <option value="">All projects</option>
            {workspaces.map((workspace) => (
              <option key={workspace.id} value={workspace.id}>
                {workspace.name}
              </option>
            ))}
          </select>
          <p className="text-xs text-muted-foreground">
            PDF reports generated from a cited AI answer, a document comparison or an extraction —
            scoped to the project where they were created.
          </p>
          <Button variant="ghost" size="sm" className="ml-auto" onClick={() => void load()}>
            <RefreshCcw className="size-3.5" />
            Refresh
          </Button>
        </CardContent>
      </Card>

      {reports.length === 0 ? (
        <EmptyState
          icon={BookOpen}
          title="No study reports yet"
          description="Save a cited AI answer, a document comparison or a structured extraction as a PDF report from its panel."
        />
      ) : (
        <Card>
          <CardContent className="p-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Report</TableHead>
                  <TableHead>Project</TableHead>
                  <TableHead>Kind</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Created</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {reports.map((report) => (
                  <TableRow key={report.id}>
                    <TableCell>
                      <div className="space-y-0.5">
                        <p className="max-w-[22rem] truncate font-medium">
                          {report.title ?? `${KIND_LABEL[report.kind] ?? report.kind} report`}
                        </p>
                        {report.error ? (
                          <p className="max-w-[22rem] truncate text-xs text-destructive">
                            {report.error}
                          </p>
                        ) : null}
                      </div>
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      {report.workspace_id
                        ? (workspaceNames[report.workspace_id] ?? "Project")
                        : "—"}
                    </TableCell>
                    <TableCell>
                      <Badge variant="muted">{KIND_LABEL[report.kind] ?? report.kind}</Badge>
                    </TableCell>
                    <TableCell>
                      <Badge variant={statusVariant(report.status)}>
                        {report.status === "queued" || report.status === "running" ? (
                          <Loader2 className="mr-1 size-3 animate-spin" />
                        ) : null}
                        {report.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      {new Date(report.created_at).toLocaleString()}
                    </TableCell>
                    <TableCell className="text-right">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={report.status !== "succeeded" || busy === report.id}
                        onClick={() => void download(report)}
                      >
                        {busy === report.id ? (
                          <Loader2 className="size-4 animate-spin" />
                        ) : (
                          <Download className="size-4" />
                        )}
                        Download
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <div className="flex items-center justify-between border-t px-4 py-2 text-xs text-muted-foreground">
              <span>PDFs are stored privately and served through short-lived URLs.</span>
              <span>
                {reports.length} report{reports.length === 1 ? "" : "s"}
              </span>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
