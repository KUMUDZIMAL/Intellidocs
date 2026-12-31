"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  FolderKanban,
  GitCompareArrows,
  Loader2,
  MessagesSquare,
  Pencil,
  Plus,
} from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/layout/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { me } from "@/lib/auth/client";
import {
  createWorkspace,
  listWorkspaces,
  updateWorkspace,
  type Workspace,
} from "@/lib/organizations/client";

const PROJECT_IDEAS = [
  "Literature Review: Retrieval-Augmented Generation",
  "Final Year Project",
  "AI-Based Healthcare Project",
  "Machine Learning Assignment",
  "Research on Large Language Models",
  "General Study Materials",
];

export function ProjectsPanel() {
  const [orgId, setOrgId] = useState<string | null>(null);
  const [projects, setProjects] = useState<Workspace[]>([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<Workspace | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async (id: string) => {
    try {
      const list = await listWorkspaces(id);
      setProjects(list);
      return list;
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not load projects");
      return [];
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await me();
        if (cancelled) return;
        setOrgId(profile.active_org_id);
        const list = await listWorkspaces(profile.active_org_id);
        if (!cancelled) setProjects(list);
      } catch {
        // fallback to empty state
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  function startCreate() {
    setEditing(null);
    setName("");
    setDescription("");
    setOpen(true);
  }

  function startEdit(project: Workspace) {
    setEditing(project);
    setName(project.name);
    setDescription(project.description ?? "");
    setOpen(true);
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!orgId || name.trim().length < 2) return;
    setBusy(true);
    try {
      if (editing) {
        await updateWorkspace(orgId, editing.id, {
          name: name.trim(),
          description: description.trim() || null,
        });
        toast.success("Project updated");
      } else {
        await createWorkspace(orgId, name.trim(), description.trim() || undefined);
        toast.success("Project created");
      }
      setOpen(false);
      await refresh(orgId);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not save project");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <Skeleton className="h-64 w-full" />;
  }

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader className="flex-row flex-wrap items-start justify-between gap-3 space-y-0">
          <div className="space-y-1">
            <CardTitle className="text-base">Your projects</CardTitle>
            <CardDescription>
              One project per paper, assignment, literature review or final-year project. Each
              project keeps its own documents, chats, searches, comparisons and reports.
            </CardDescription>
          </div>
          <Button size="sm" onClick={startCreate}>
            <Plus className="size-4" />
            New project
          </Button>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-2">
            {PROJECT_IDEAS.slice(0, 4).map((idea) => (
              <button
                key={idea}
                type="button"
                onClick={() => {
                  setEditing(null);
                  setName(idea);
                  setDescription("");
                  setOpen(true);
                }}
                className="rounded-full border px-3 py-1 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
              >
                {idea}
              </button>
            ))}
          </div>
        </CardContent>
      </Card>

      {projects.length === 0 ? (
        <EmptyState
          icon={FolderKanban}
          title="Create your first study project"
          description="Give it a purpose like “Final Year Project” or “Research on Large Language Models”, then upload your PDFs."
          action={
            <Button size="sm" onClick={startCreate}>
              <Plus className="size-4" />
              New project
            </Button>
          }
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {projects.map((project) => (
            <Card key={project.id} className="flex flex-col">
              <CardHeader className="flex-row items-start justify-between gap-2 space-y-0">
                <div className="min-w-0 space-y-1">
                  <CardTitle className="flex items-center gap-2 text-base">
                    <FolderKanban className="size-4 shrink-0 text-primary" />
                    <span className="truncate">{project.name}</span>
                  </CardTitle>
                  <CardDescription className="line-clamp-2">
                    {project.description || "No description yet."}
                  </CardDescription>
                </div>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Edit ${project.name}`}
                  onClick={() => startEdit(project)}
                >
                  <Pencil className="size-4" />
                </Button>
              </CardHeader>
              <CardContent className="flex flex-1 flex-col justify-between gap-4">
                <div className="flex flex-wrap gap-1.5">
                  <Badge variant={project.ready_count > 0 ? "success" : "muted"}>
                    {project.ready_count}/{project.document_count} docs ready
                  </Badge>
                  <Badge variant="muted">
                    <MessagesSquare className="mr-1 size-3" />
                    {project.conversation_count} chats
                  </Badge>
                  <Badge variant="muted">
                    <GitCompareArrows className="mr-1 size-3" />
                    {project.comparison_count}
                  </Badge>
                  <Badge variant="muted">
                    <BookOpen className="mr-1 size-3" />
                    {project.report_count} reports
                  </Badge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-xs text-muted-foreground">
                    Created {new Date(project.created_at).toLocaleDateString()}
                  </span>
                  <Button asChild size="sm" variant="outline">
                    <Link href={`/projects/${project.id}`}>
                      Open project
                      <ArrowRight className="size-4" />
                    </Link>
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <Dialog open={open} onOpenChange={(next) => !busy && setOpen(next)}>
        <DialogContent className="sm:max-w-lg">
          <form onSubmit={submit}>
            <DialogHeader>
              <DialogTitle>{editing ? "Edit project" : "New study project"}</DialogTitle>
              <DialogDescription>
                Name the project after what you are studying or working on. You can change it later.
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-4 py-4">
              <div className="space-y-2">
                <Label htmlFor="project-name">Project name</Label>
                <Input
                  id="project-name"
                  placeholder="e.g. Literature Review: Retrieval-Augmented Generation"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  maxLength={200}
                  required
                  autoFocus
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="project-description">Description (optional)</Label>
                <Textarea
                  id="project-description"
                  placeholder="What are you trying to understand, compare or produce? e.g. Compare methods and datasets across 4 RAG papers."
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                  maxLength={600}
                  rows={3}
                />
              </div>
              {!editing ? (
                <div className="space-y-2">
                  <p className="text-xs font-medium text-muted-foreground">Quick ideas</p>
                  <div className="flex flex-wrap gap-1.5">
                    {PROJECT_IDEAS.map((idea) => (
                      <button
                        key={idea}
                        type="button"
                        className="rounded-full border px-2.5 py-1 text-xs text-muted-foreground hover:bg-muted hover:text-foreground"
                        onClick={() => setName(idea)}
                      >
                        {idea}
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
            <DialogFooter>
              <Button type="button" variant="ghost" disabled={busy} onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={busy || name.trim().length < 2}>
                {busy ? <Loader2 className="size-4 animate-spin" /> : null}
                {editing ? "Save changes" : "Create project"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
