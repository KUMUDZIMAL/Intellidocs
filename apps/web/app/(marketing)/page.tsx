import Link from "next/link";
import {
  ArrowRight,
  BookOpen,
  FileText,
  FolderKanban,
  GitCompareArrows,
  ScanText,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const features = [
  {
    icon: FolderKanban,
    title: "Purpose-based projects",
    description:
      "Create a project for each paper, assignment, literature review or final-year project — documents, chats and reports stay together.",
  },
  {
    icon: Sparkles,
    title: "Ask with citations",
    description:
      "Ask for simple explanations, methodology summaries or limitations. Every answer cites exact pages and is verified against the source text.",
  },
  {
    icon: GitCompareArrows,
    title: "Compare documents",
    description:
      "Compare papers or reports across research problems, methods, datasets, results and limitations — or any custom criteria you choose.",
  },
  {
    icon: ScanText,
    title: "Structured extraction",
    description:
      "Choose a schema such as research metadata or findings, and extract validated fields across one or many study documents.",
  },
  {
    icon: FileText,
    title: "Searchable study library",
    description:
      "Upload papers, lecture notes, textbooks and project reports. Hybrid dense + keyword retrieval finds the right passage even in long PDFs.",
  },
  {
    icon: ShieldCheck,
    title: "Verification-first AI",
    description:
      "Quotes and page references are checked before being shown as verified, so you can trust the evidence when writing or revising.",
  },
  {
    icon: BookOpen,
    title: "Downloadable reports",
    description:
      "Turn conversations, comparisons and extractions into PDF reports with executive summaries, support quotes and source appendices.",
  },
];

const projectIdeas = [
  "Literature Review: Retrieval-Augmented Generation",
  "AI-Based Healthcare Project",
  "Final Year Project",
  "Machine Learning Assignment",
  "Research on Large Language Models",
  "General Study Materials",
];

const workflow = [
  { step: "1", title: "Create a project", body: "Name it after your goal or subject." },
  {
    step: "2",
    title: "Upload your material",
    body: "Papers, notes, chapters and reports as PDFs.",
  },
  { step: "3", title: "Ask, compare, extract", body: "Work across all documents in that project." },
  {
    step: "4",
    title: "Export a report",
    body: "Keep a cited summary for your notes or submission draft.",
  },
];

export default function MarketingHomePage() {
  return (
    <div className="container flex flex-col gap-20 py-16 sm:py-24">
      <section className="mx-auto flex max-w-3xl flex-col items-center gap-6 text-center">
        <Badge variant="secondary" className="gap-1.5">
          <Sparkles className="size-3.5" />
          Academic document intelligence
        </Badge>
        <h1 className="text-balance text-4xl font-semibold tracking-tight sm:text-6xl">
          Study smarter across all of your documents.
        </h1>
        <p className="max-w-2xl text-pretty text-lg text-muted-foreground">
          IntelliDocs helps students, researchers and independent learners understand, compare and
          summarise papers, notes, textbooks and project reports — with grounded answers and
          page-level citations.
        </p>
        <div className="flex flex-wrap items-center justify-center gap-3">
          <Button asChild size="lg">
            <Link href="/register">
              Start your first project
              <ArrowRight className="size-4" />
            </Link>
          </Button>
          <Button asChild size="lg" variant="outline">
            <Link href="/login">Sign in</Link>
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">
          Bring your own PDFs — research papers, lecture notes, assignments and project reports.
        </p>
      </section>

      <section className="space-y-6">
        <div className="text-center">
          <h2 className="text-2xl font-semibold tracking-tight">
            One project, one complete study workflow
          </h2>
          <p className="mt-2 text-sm text-muted-foreground">
            Everything is organised around what you are studying, not your degree or discipline.
          </p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {workflow.map((item) => (
            <Card key={item.step}>
              <CardHeader>
                <span className="flex size-8 items-center justify-center rounded-full bg-primary/10 text-sm font-semibold text-primary">
                  {item.step}
                </span>
                <CardTitle className="text-base">{item.title}</CardTitle>
                <CardDescription>{item.body}</CardDescription>
              </CardHeader>
              <CardContent />
            </Card>
          ))}
        </div>
      </section>

      <section className="space-y-6">
        <div className="text-center">
          <h2 className="text-2xl font-semibold tracking-tight">
            Built for understanding, not just chatting
          </h2>
          <p className="mt-2 text-sm text-muted-foreground">
            Retrieval, comparison, extraction and reporting all share the same verified source
            chunks.
          </p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {features.map((feature) => (
            <Card key={feature.title}>
              <CardHeader className="flex-row items-start gap-3 space-y-0">
                <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary">
                  <feature.icon className="size-4" />
                </span>
                <div className="space-y-1">
                  <CardTitle className="text-base">{feature.title}</CardTitle>
                  <CardDescription>{feature.description}</CardDescription>
                </div>
              </CardHeader>
              <CardContent />
            </Card>
          ))}
        </div>
      </section>

      <section className="rounded-xl border bg-muted/20 p-8 sm:p-12">
        <div className="flex flex-col items-start gap-6 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-3">
            <h2 className="text-2xl font-semibold tracking-tight">
              Create a project for your goal
            </h2>
            <p className="max-w-xl text-sm text-muted-foreground">
              Project names are completely up to you. A few examples from students and researchers:
            </p>
            <div className="flex flex-wrap gap-2">
              {projectIdeas.map((idea) => (
                <Badge key={idea} variant="muted">
                  {idea}
                </Badge>
              ))}
            </div>
          </div>
          <Button asChild size="lg">
            <Link href="/register">
              Get started
              <ArrowRight className="size-4" />
            </Link>
          </Button>
        </div>
      </section>
    </div>
  );
}
