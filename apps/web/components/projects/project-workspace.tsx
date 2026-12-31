"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  FileText,
  FolderKanban,
  GitCompareArrows,
  Info,
  MessagesSquare,
  ScanText,
  Search,
  Sparkles,
  Upload,
} from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/layout/empty-state";
import { PageHeader } from "@/components/layout/page-header";
import { StatCard } from "@/components/layout/stat-card";
import { Badge, type BadgeProps } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { me } from "@/lib/auth/client";
import { listConversations, type ConversationSummary } from "@/lib/chat/client";
import { listDocuments, type DocumentSummary } from "@/lib/documents/client";
import {
  listComparisons,
  listExtractions,
  type ComparisonRecord,
  type ExtractionRecord,
} from "@/lib/intelligence/client";
import { listWorkspaces, type Workspace } from "@/lib/organizations/client";
import { rememberActiveProject } from "@/lib/projects/selection";
import { listReports, type ReportRecord } from "@/lib/reports/client";
import { getSearchHistory, type SearchHistoryItem } from "@/lib/search/client";

function dateLabel(value: string): string {
  return new Date(value).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function docVariant(status: string): BadgeProps["variant"] {
  if (status === "ready") return "success";
  if (status === "failed") return "destructive";
  if (status === "parsing" || status === "embedding") return "warning";
  return "muted";
}

const QUICK_ACTIONS = [
  {
    title: "Document Library",
    description: "Upload papers, notes and reports, or inspect extracted pages.",
    icon: FileText,
    suffix: "/documents",
    cta: "Open library",
  },
  {
    title: "AI Research Assistant",
    description: "Ask cited questions across this project's documents.",
    icon: Sparkles,
    suffix: "/assistant",
    cta: "Ask questions",
  },
  {
    title: "Compare Documents",
    description: "Compare methods, results, limitations or custom criteria.",
    icon: GitCompareArrows,
    suffix: "/compare",
    cta: "Compare",
  },
  {
    title: "Information Extraction",
    description: "Extract research metadata, findings or project requirements.",
    icon: ScanText,
    suffix: "/extract",
    cta: "Extract fields",
  },
  {
    title: "Reports",
    description: "Download PDF summaries with verified quotes and appendices.",
    icon: BookOpen,
    suffix: "/reports",
    cta: "View reports",
  },
];

export function ProjectWorkspace({ projectId }: { projectId: string }) {
  const [project, setProject] = useState<Workspace | null>(null);
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [comparisons, setComparisons] = useState<ComparisonRecord[]>([]);
  const [extractions, setExtractions] = useState<ExtractionRecord[]>([]);
  const [reports, setReports] = useState<ReportRecord[]>([]);
  const [searches, setSearches] = useState<SearchHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);

  const load = useCallback(async () => {
    try {
      const profile = await me();
      const list = await listWorkspaces(profile.active_org_id);
      const match = list.find((workspace) => workspace.id === projectId);
      if (!match) {
        setNotFound(true);
        return;
      }
      setProject(match);
      rememberActiveProject(match.id);
      const [docResult, convList, compList, extList, reportList, searchList] = await Promise.all([
        listDocuments(projectId, { limit: 5 }),
        listConversations(projectId),
        listComparisons(projectId),
        listExtractions(projectId),
        listReports(projectId),
        getSearchHistory(projectId, 5),
      ]);
      setDocuments(docResult.items);
      setConversations(convList);
      setComparisons(compList);
      setExtractions(extList);
      setReports(reportList);
      setSearches(searchList);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not load project");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading) {
    return <Skeleton className="h-[32rem] w-full" />;
  }

  if (notFound || !project) {
    return (
      <EmptyState
        icon={FolderKanban}
        title="Project not found"
        description="This project may have been created in a different study space."
        action={
          <Button asChild size="sm">
            <Link href="/projects">Back to My Projects</Link>
          </Button>
        }
      />
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={project.name}
        description={
          project.description || "A focused study workspace for this project's documents."
        }
        actions={
          <>
            <Button asChild variant="outline" size="sm">
              <Link href={`/projects`}>
                <FolderKanban className="size-4" />
                All projects
              </Link>
            </Button>
            <Button asChild size="sm">
              <Link href={`/documents?project=${project.id}`}>
                <Upload className="size-4" />
                Upload documents
              </Link>
            </Button>
          </>
        }
      />

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard
          label="Documents"
          value={`${project.ready_count}/${project.document_count}`}
          hint="Ready for AI / total uploaded"
          icon={FileText}
        />
        <StatCard
          label="AI conversations"
          value={String(project.conversation_count)}
          hint="Chats grounded in this project"
          icon={MessagesSquare}
        />
        <StatCard
          label="Comparisons"
          value={String(project.comparison_count)}
          hint="Completed aspect-by-aspect comparisons"
          icon={GitCompareArrows}
        />
        <StatCard
          label="Extractions"
          value={String(project.extraction_count)}
          hint="Completed structured extractions"
          icon={ScanText}
        />
        <StatCard
          label="Reports"
          value={String(project.report_count)}
          hint="Generated PDF reports"
          icon={BookOpen}
        />
      </section>

      {project.document_count === 0 ? (
        <Card className="border-primary/30 bg-primary/[0.03]">
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-3 space-y-0">
            <div className="space-y-1">
              <CardTitle className="flex items-center gap-2 text-base">
                <Info className="size-4 text-primary" />
                Start with your study material
              </CardTitle>
              <CardDescription>
                Upload research papers, lecture notes, textbook chapters or project reports as PDFs.
                Processing takes a few seconds per document.
              </CardDescription>
            </div>
            <Button asChild size="sm">
              <Link href={`/documents?project=${project.id}`}>
                <Upload className="size-4" />
                Upload PDFs
              </Link>
            </Button>
          </CardHeader>
        </Card>
      ) : null}

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {QUICK_ACTIONS.map((action) => (
          <Card key={action.title} className="flex flex-col">
            <CardHeader className="space-y-2">
              <span className="flex size-9 items-center justify-center rounded-md bg-primary/10 text-primary">
                <action.icon className="size-4" />
              </span>
              <CardTitle className="text-sm">{action.title}</CardTitle>
              <CardDescription className="text-xs">{action.description}</CardDescription>
            </CardHeader>
            <CardContent className="mt-auto">
              <Button asChild size="sm" variant="outline" className="w-full">
                <Link href={`${action.suffix}?project=${project.id}`}>
                  {action.cta}
                  <ArrowRight className="size-4" />
                </Link>
              </Button>
            </CardContent>
          </Card>
        ))}
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle className="text-base">Recent documents</CardTitle>
              <CardDescription>Latest uploads and processing status.</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link href={`/documents?project=${project.id}`}>View all</Link>
            </Button>
          </CardHeader>
          <CardContent className="space-y-2">
            {documents.length === 0 ? (
              <p className="text-sm text-muted-foreground">No documents uploaded yet.</p>
            ) : (
              documents.map((document) => (
                <Link
                  key={document.id}
                  href={`/documents/${document.id}`}
                  className="flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm hover:bg-muted/50"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <FileText className="size-4 shrink-0 text-muted-foreground" />
                    <span className="truncate">{document.title}</span>
                  </span>
                  <Badge variant={docVariant(document.status)}>{document.status}</Badge>
                </Link>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle className="text-base">Recent AI conversations</CardTitle>
              <CardDescription>Questions asked inside this project.</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link href={`/assistant?project=${project.id}`}>Open assistant</Link>
            </Button>
          </CardHeader>
          <CardContent className="space-y-2">
            {conversations.length === 0 ? (
              <p className="text-sm text-muted-foreground">No conversations yet.</p>
            ) : (
              conversations.slice(0, 5).map((conversation) => (
                <Link
                  key={conversation.id}
                  href={`/assistant?project=${project.id}`}
                  className="flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm hover:bg-muted/50"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <MessagesSquare className="size-4 shrink-0 text-muted-foreground" />
                    <span className="truncate">{conversation.title}</span>
                  </span>
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {dateLabel(conversation.updated_at)}
                  </span>
                </Link>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle className="text-base">Search history</CardTitle>
              <CardDescription>Recent hybrid searches in this project.</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link href={`/assistant?project=${project.id}&tab=search`}>Search evidence</Link>
            </Button>
          </CardHeader>
          <CardContent className="space-y-2">
            {searches.length === 0 ? (
              <p className="text-sm text-muted-foreground">No searches recorded yet.</p>
            ) : (
              searches.map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <Search className="size-4 shrink-0 text-muted-foreground" />
                    <span className="truncate">{item.query}</span>
                  </span>
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {item.result_count} sources
                  </span>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle className="text-base">Comparisons & extractions</CardTitle>
              <CardDescription>Analysis jobs created for this project.</CardDescription>
            </div>
            <div className="flex gap-1">
              <Button asChild variant="ghost" size="sm">
                <Link href={`/compare?project=${project.id}`}>Compare</Link>
              </Button>
              <Button asChild variant="ghost" size="sm">
                <Link href={`/extract?project=${project.id}`}>Extract</Link>
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-2">
            {comparisons.length === 0 && extractions.length === 0 ? (
              <p className="text-sm text-muted-foreground">No comparisons or extractions yet.</p>
            ) : (
              <>
                {comparisons.slice(0, 3).map((comparison) => (
                  <div
                    key={comparison.id}
                    className="flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm"
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <GitCompareArrows className="size-4 shrink-0 text-muted-foreground" />
                      <span className="truncate">
                        {comparison.aspects.join(", ") || "Document comparison"}
                      </span>
                    </span>
                    <Badge variant={comparison.status === "succeeded" ? "success" : "muted"}>
                      {comparison.status}
                    </Badge>
                  </div>
                ))}
                {extractions.slice(0, 3).map((extraction) => (
                  <div
                    key={extraction.id}
                    className="flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm"
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <ScanText className="size-4 shrink-0 text-muted-foreground" />
                      <span className="truncate">{extraction.name}</span>
                    </span>
                    <Badge variant={extraction.status === "succeeded" ? "success" : "muted"}>
                      {extraction.status}
                    </Badge>
                  </div>
                ))}
              </>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle className="text-base">Generated reports</CardTitle>
              <CardDescription>PDF reports created from this project.</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link href={`/reports?project=${project.id}`}>All reports</Link>
            </Button>
          </CardHeader>
          <CardContent className="space-y-2">
            {reports.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No reports yet. Save an AI answer, comparison or extraction as a PDF report.
              </p>
            ) : (
              reports.slice(0, 5).map((report) => (
                <div
                  key={report.id}
                  className="flex items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <BookOpen className="size-4 shrink-0 text-muted-foreground" />
                    <span className="truncate">{report.title ?? `${report.kind} report`}</span>
                  </span>
                  <Badge variant={report.status === "succeeded" ? "success" : "muted"}>
                    {report.status}
                  </Badge>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
