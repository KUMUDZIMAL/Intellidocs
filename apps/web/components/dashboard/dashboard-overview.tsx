"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  FileText,
  FolderKanban,
  GitCompareArrows,
  Loader2,
  MessagesSquare,
  Plus,
  Search,
  Sparkles,
} from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/layout/empty-state";
import { StatCard } from "@/components/layout/stat-card";
import { Badge, type BadgeProps } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getDashboard, type DashboardOverview } from "@/lib/dashboard/client";

function statusVariant(status: string): BadgeProps["variant"] {
  if (status === "ready" || status === "succeeded") return "success";
  if (status === "failed") return "destructive";
  if (status === "parsing" || status === "embedding" || status === "running") return "warning";
  return "muted";
}

function timeLabel(value: string): string {
  return new Date(value).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function DashboardOverviewPanel() {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const overview = await getDashboard();
        if (!cancelled) setData(overview);
      } catch (error) {
        if (!cancelled) {
          toast.error(error instanceof Error ? error.message : "Could not load dashboard");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <Skeleton key={index} className="h-28 w-full" />
          ))}
        </div>
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (!data) {
    return (
      <EmptyState
        icon={FolderKanban}
        title="Dashboard unavailable"
        description="Refresh the page to try loading your study overview again."
      />
    );
  }

  const { stats } = data;

  if (stats.projects === 0) {
    return (
      <EmptyState
        icon={FolderKanban}
        title="Start with a study project"
        description="Create a project for what you are studying — a paper, assignment, literature review or final-year project — then upload your PDFs."
        action={
          <Button asChild>
            <Link href="/projects">
              <Plus className="size-4" />
              Create your first project
            </Link>
          </Button>
        }
      />
    );
  }

  return (
    <div className="space-y-6">
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Projects"
          value={String(stats.projects)}
          hint="Purpose-based study workspaces"
          icon={FolderKanban}
        />
        <StatCard
          label="Documents"
          value={String(stats.documents)}
          hint={`${stats.ready_documents} ready · ${stats.processing_documents} processing`}
          icon={FileText}
        />
        <StatCard
          label="AI conversations"
          value={String(stats.conversations)}
          hint={`${stats.searches} hybrid searches recorded`}
          icon={MessagesSquare}
        />
        <StatCard
          label="Reports"
          value={String(stats.reports)}
          hint={`${stats.comparisons} comparisons · ${stats.extractions} extractions`}
          icon={BookOpen}
        />
      </section>

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-semibold tracking-tight">Recent projects</h2>
            <p className="text-xs text-muted-foreground">
              Jump back into a paper, assignment or study collection.
            </p>
          </div>
          <Button asChild variant="ghost" size="sm">
            <Link href="/projects">
              My Projects
              <ArrowRight className="size-4" />
            </Link>
          </Button>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data.projects.slice(0, 3).map((project) => (
            <Card key={project.id} className="flex flex-col">
              <CardHeader className="space-y-1">
                <CardTitle className="flex items-center gap-2 text-base">
                  <FolderKanban className="size-4 text-primary" />
                  <span className="truncate">{project.name}</span>
                </CardTitle>
                <CardDescription className="line-clamp-2">
                  {project.description || "No description yet."}
                </CardDescription>
              </CardHeader>
              <CardContent className="mt-auto flex items-center justify-between gap-2">
                <div className="flex flex-wrap gap-1">
                  <Badge variant={project.ready_count > 0 ? "success" : "muted"}>
                    {project.ready_count}/{project.document_count} docs
                  </Badge>
                  <Badge variant="muted">{project.conversation_count} chats</Badge>
                </div>
                <Button asChild size="sm" variant="outline">
                  <Link href={`/projects/${project.id}`}>Open</Link>
                </Button>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>

      <section className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle className="text-base">Recently uploaded documents</CardTitle>
              <CardDescription>Latest uploads and processing status.</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link href="/documents">Document Library</Link>
            </Button>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.recent_documents.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No documents yet. Open a project and upload your first PDF.
              </p>
            ) : (
              data.recent_documents.map((document) => (
                <Link
                  key={document.id}
                  href={`/documents/${document.id}`}
                  className="flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm hover:bg-muted/50"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <FileText className="size-4 shrink-0 text-muted-foreground" />
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{document.title}</span>
                      <span className="block truncate text-xs text-muted-foreground">
                        {document.workspace_name}
                      </span>
                    </span>
                  </span>
                  <Badge variant={statusVariant(document.status)}>{document.status}</Badge>
                </Link>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle className="text-base">Recent AI conversations</CardTitle>
              <CardDescription>Citation-grounded questions you asked.</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link href="/assistant">AI Research Assistant</Link>
            </Button>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.recent_conversations.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No conversations yet. Ask a question about your uploaded documents.
              </p>
            ) : (
              data.recent_conversations.map((conversation) => (
                <Link
                  key={conversation.id}
                  href={`/assistant?project=${conversation.workspace_id}`}
                  className="flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm hover:bg-muted/50"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <MessagesSquare className="size-4 shrink-0 text-muted-foreground" />
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{conversation.title}</span>
                      <span className="block truncate text-xs text-muted-foreground">
                        {conversation.workspace_name}
                      </span>
                    </span>
                  </span>
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {timeLabel(conversation.updated_at)}
                  </span>
                </Link>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle className="text-base">Recent comparisons & searches</CardTitle>
              <CardDescription>Compare documents or revisit a search.</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link href="/compare">Compare Documents</Link>
            </Button>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.recent_comparisons.length === 0 && data.recent_searches.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Compare two papers or search your project evidence to see activity here.
              </p>
            ) : (
              <>
                {data.recent_comparisons.slice(0, 3).map((comparison) => (
                  <Link
                    key={comparison.id}
                    href={`/compare?project=${comparison.workspace_id ?? ""}`}
                    className="flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm hover:bg-muted/50"
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <GitCompareArrows className="size-4 shrink-0 text-muted-foreground" />
                      <span className="min-w-0">
                        <span className="block truncate font-medium">
                          {comparison.aspects.join(", ") || "Document comparison"}
                        </span>
                        <span className="block truncate text-xs text-muted-foreground">
                          {comparison.workspace_name}
                        </span>
                      </span>
                    </span>
                    <Badge variant={statusVariant(comparison.status)}>{comparison.status}</Badge>
                  </Link>
                ))}
                {data.recent_searches.slice(0, 3).map((item) => (
                  <Link
                    key={item.id}
                    href={`/assistant?project=${item.workspace_id}&tab=search`}
                    className="flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm hover:bg-muted/50"
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <Search className="size-4 shrink-0 text-muted-foreground" />
                      <span className="min-w-0">
                        <span className="block truncate font-medium">{item.query}</span>
                        <span className="block truncate text-xs text-muted-foreground">
                          {item.workspace_name}
                        </span>
                      </span>
                    </span>
                    <Badge variant="muted">{item.result_count} sources</Badge>
                  </Link>
                ))}
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle className="text-base">Recent reports</CardTitle>
              <CardDescription>PDF summaries ready to download.</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link href="/reports">Reports</Link>
            </Button>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.recent_reports.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No reports yet. Save an answer, comparison or extraction as a PDF from its panel.
              </p>
            ) : (
              data.recent_reports.map((report) => (
                <Link
                  key={report.id}
                  href={`/reports${report.workspace_id ? `?project=${report.workspace_id}` : ""}`}
                  className="flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm hover:bg-muted/50"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <BookOpen className="size-4 shrink-0 text-muted-foreground" />
                    <span className="min-w-0">
                      <span className="block truncate font-medium">
                        {report.title ?? `${report.kind} report`}
                      </span>
                      <span className="block truncate text-xs text-muted-foreground">
                        {report.kind} · {report.workspace_name}
                      </span>
                    </span>
                  </span>
                  <Badge variant={statusVariant(report.status)}>{report.status}</Badge>
                </Link>
              ))
            )}
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <Sparkles className="size-4 text-primary" />
              Ask a cited question
            </CardTitle>
            <CardDescription className="text-xs">
              “Explain the methodology in simpler language” or “What are the limitations?”
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild variant="outline" size="sm" className="w-full">
              <Link href="/assistant">Open AI Research Assistant</Link>
            </Button>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <GitCompareArrows className="size-4 text-primary" />
              Compare two documents
            </CardTitle>
            <CardDescription className="text-xs">
              Compare research problems, methods, datasets, results and limitations.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild variant="outline" size="sm" className="w-full">
              <Link href="/compare">Open Compare Documents</Link>
            </Button>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <Loader2 className="size-4 text-primary" />
              Upload study material
            </CardTitle>
            <CardDescription className="text-xs">
              Papers, lecture notes, book chapters, assignments and project reports.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild variant="outline" size="sm" className="w-full">
              <Link href="/documents">Open Document Library</Link>
            </Button>
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
