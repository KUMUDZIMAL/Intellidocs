"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  Clock,
  FileText,
  Loader2,
  Search,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/layout/empty-state";
import { HighlightedText } from "@/components/search/highlighted-text";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { me } from "@/lib/auth/client";
import { listWorkspaces, type Workspace } from "@/lib/organizations/client";
import { rememberActiveProject, resolveProjectSelection } from "@/lib/projects/selection";
import {
  getSearchHistory,
  searchWorkspace,
  type SearchHistoryItem,
  type SearchResponse,
} from "@/lib/search/client";

const STOPWORDS = new Set([
  "what",
  "when",
  "where",
  "which",
  "who",
  "whom",
  "whose",
  "why",
  "how",
  "did",
  "does",
  "was",
  "were",
  "are",
  "the",
  "and",
  "for",
  "from",
  "with",
  "this",
  "that",
  "these",
  "those",
  "about",
  "into",
  "over",
  "under",
  "have",
  "has",
  "had",
  "been",
  "will",
  "would",
  "could",
  "should",
  "there",
  "their",
  "them",
  "then",
  "than",
  "also",
  "not",
  "but",
  "can",
  "its",
  "our",
  "your",
  "his",
  "her",
  "all",
  "any",
  "more",
  "most",
]);

function queryKeywords(query: string): string[] {
  return query
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((word) => word.length >= 3 && !STOPWORDS.has(word));
}

export function SearchPanel({ initialWorkspaceId }: { initialWorkspaceId?: string } = {}) {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [history, setHistory] = useState<SearchHistoryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [initialising, setInitialising] = useState(true);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await me();
        const list = await listWorkspaces(profile.active_org_id);
        if (cancelled) return;
        setWorkspaces(list);
        setWorkspaceId(resolveProjectSelection(list, initialWorkspaceId));
      } catch (error) {
        if (!cancelled) {
          toast.error(error instanceof Error ? error.message : "Could not load projects");
        }
      } finally {
        if (!cancelled) setInitialising(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [initialWorkspaceId]);

  useEffect(() => {
    if (!workspaceId) {
      setHistory([]);
      return;
    }
    let cancelled = false;
    getSearchHistory(workspaceId, 8)
      .then((rows) => {
        if (!cancelled) setHistory(rows);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [workspaceId]);

  async function executeSearch(text: string) {
    const trimmed = text.trim();
    if (!workspaceId || !trimmed) return;
    setLoading(true);
    try {
      setResult(await searchWorkspace(workspaceId, trimmed));
      const rows = await getSearchHistory(workspaceId, 8);
      setHistory(rows);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Search failed");
    } finally {
      setLoading(false);
    }
  }

  function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void executeSearch(query);
  }

  if (initialising) {
    return <Skeleton className="h-40 w-full" />;
  }

  const keywords = result ? queryKeywords(result.query) : [];

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="p-4">
          <form className="flex flex-col gap-3 sm:flex-row" onSubmit={onSubmit}>
            <select
              aria-label="Project"
              className="h-9 rounded-md border bg-background px-3 text-sm"
              value={workspaceId ?? ""}
              onChange={(event) => {
                setWorkspaceId(event.target.value);
                rememberActiveProject(event.target.value);
                setResult(null);
              }}
            >
              {workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>
                  {workspace.name}
                </option>
              ))}
            </select>
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                className="pl-8"
                placeholder="e.g. Explain the methodology or summarize the key findings"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </div>
            <Button type="submit" disabled={loading || !workspaceId || !query.trim()}>
              {loading ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Search className="size-4" />
              )}
              Search
            </Button>
          </form>
          <p className="mt-2 text-xs text-muted-foreground">
            Hybrid search (dense + keyword, optional rerank) with an AI answer whose citations are
            verified against the exact source pages.
          </p>
        </CardContent>
      </Card>

      {history.length > 0 ? (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm">
              <Clock className="size-4 text-muted-foreground" />
              Recent searches in this project
            </CardTitle>
            <CardDescription className="text-xs">
              Click a previous question to run it again.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {history.map((item) => (
              <button
                key={item.id}
                type="button"
                disabled={loading}
                onClick={() => {
                  setQuery(item.query);
                  void executeSearch(item.query);
                }}
                className="max-w-full rounded-full border px-3 py-1.5 text-left text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-50"
              >
                <span className="font-medium text-foreground">{item.query}</span>
                <span className="ml-2 text-[10px]">{item.result_count} sources</span>
              </button>
            ))}
          </CardContent>
        </Card>
      ) : null}

      {loading ? (
        <div className="flex items-center gap-2 rounded-lg border border-dashed px-4 py-6 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" />
          Retrieving sources and generating a verified answer…
        </div>
      ) : !result ? (
        <EmptyState
          icon={Search}
          title="Search across your study material"
          description="Find the exact passage in papers, notes or reports, with a short AI answer grounded in cited evidence."
        />
      ) : result.results.length === 0 ? (
        <EmptyState
          icon={FileText}
          title="No matches"
          description="Try different wording, or confirm the document finished embedding (status Ready)."
        />
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <Badge variant="muted">{result.results.length} sources</Badge>
            <Badge variant="muted">dense {result.dense_hits}</Badge>
            <Badge variant="muted">bm25 {result.bm25_hits}</Badge>
            <Badge variant={result.reranked ? "success" : "muted"}>
              {result.reranked ? "reranked" : "rrf only"}
            </Badge>
            <span>{result.timings_ms.total ?? 0} ms</span>
          </div>
          {result.rewritten_query !== result.query ? (
            <p className="text-xs text-muted-foreground">
              Interpreted as: <span className="text-foreground">{result.rewritten_query}</span>
            </p>
          ) : null}

          {result.answer ? (
            <Card className="border-primary/40 bg-primary/[0.03]">
              <CardHeader className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Sparkles className="size-4 text-primary" />
                    AI Answer
                  </CardTitle>
                  <Badge variant="muted">
                    {result.answer_mode === "llm" ? "AI generated" : "extractive fallback"}
                  </Badge>
                  {result.answer_verified === true ? (
                    <Badge variant="success">
                      <CheckCircle2 className="mr-1 size-3" />
                      verified
                    </Badge>
                  ) : result.answer_verified === false ? (
                    <Badge variant="destructive">
                      <ShieldAlert className="mr-1 size-3" />
                      unverified
                    </Badge>
                  ) : null}
                  {result.answer_mode === "llm" && typeof result.grounding === "number" ? (
                    <Badge variant="muted">grounding {Math.round(result.grounding * 100)}%</Badge>
                  ) : null}
                </div>
                <CardDescription>
                  Summarised from the retrieved sources. Every citation below is checked against the
                  actual document text.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <p className="whitespace-pre-wrap text-sm leading-relaxed">{result.answer}</p>

                {result.answer_citations.length > 0 ? (
                  <div className="space-y-2">
                    <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                      Citations
                    </p>
                    {result.answer_citations.map((citation, index) => (
                      <div
                        key={`${citation.chunk_id}-${index}`}
                        className="rounded-md border bg-background/70 p-3"
                      >
                        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                          <span className="font-medium text-foreground">
                            [{index + 1}] {citation.document_title}
                          </span>
                          {citation.page_no ? <span>page {citation.page_no}</span> : null}
                          <Badge variant={citation.verified ? "success" : "destructive"}>
                            {citation.verified ? "verified" : "unverified"}
                          </Badge>
                          <Link
                            href={`/documents/${citation.document_id}`}
                            className="ml-auto text-primary hover:underline"
                          >
                            Open document
                          </Link>
                        </div>
                        <blockquote className="mt-2 border-l-2 border-primary/50 pl-3 text-sm leading-relaxed">
                          <HighlightedText
                            text={`“${citation.quote}”`}
                            phrases={[citation.quote]}
                          />
                        </blockquote>
                      </div>
                    ))}
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ) : null}

          <div className="space-y-3">
            <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Sources (key evidence highlighted)
            </p>
            {result.results.map((hit, index) => {
              const hitQuotes = result.answer_citations
                .filter((citation) => citation.chunk_id === hit.chunk_id)
                .map((citation) => citation.quote);
              return (
                <Card key={hit.chunk_id}>
                  <CardHeader className="flex-row items-start justify-between space-y-0">
                    <div className="min-w-0 space-y-1">
                      <CardTitle className="flex items-center gap-2 text-base">
                        <span className="flex size-6 items-center justify-center rounded-full bg-muted text-xs">
                          {index + 1}
                        </span>
                        <span className="truncate">{hit.document_title}</span>
                      </CardTitle>
                      <CardDescription>
                        Page {hit.page_start}
                        {hit.page_end > hit.page_start ? `–${hit.page_end}` : ""}
                      </CardDescription>
                    </div>
                    <Badge variant="secondary">{hit.score.toFixed(3)}</Badge>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <p className="whitespace-pre-wrap text-sm leading-relaxed text-muted-foreground">
                      <HighlightedText text={hit.text} phrases={hitQuotes} keywords={keywords} />
                    </p>
                    <div className="flex items-center justify-between">
                      <span className="text-xs text-muted-foreground">
                        dense {hit.dense_score?.toFixed(3) ?? "—"} · bm25{" "}
                        {hit.bm25_score?.toFixed(3) ?? "—"}
                      </span>
                      <Button asChild variant="ghost" size="sm">
                        <Link href={`/documents/${hit.document_id}`}>
                          Open document
                          <ArrowRight className="size-4" />
                        </Link>
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
