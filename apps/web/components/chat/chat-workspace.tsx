"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  FileDown,
  FileText,
  Loader2,
  MessageSquarePlus,
  RotateCcw,
  Send,
  ShieldAlert,
  Sparkles,
  Square,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/layout/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { me } from "@/lib/auth/client";
import {
  chatSocketUrl,
  createConversation,
  deleteConversation,
  getConversation,
  listConversations,
  postMessage,
  regenerateMessage,
  type ChatEvent,
  type ChatMessage,
  type Citation,
  type ConversationSummary,
} from "@/lib/chat/client";
import { listDocuments, type DocumentSummary } from "@/lib/documents/client";
import { createReport } from "@/lib/reports/client";
import { listWorkspaces, type Workspace } from "@/lib/organizations/client";
import { rememberActiveProject, resolveProjectSelection } from "@/lib/projects/selection";

const STAGE_LABEL: Record<string, string> = {
  supervisor: "Routing",
  retrieve: "Retrieving evidence",
  generate: "Writing answer",
  verify: "Verifying citations",
  repair: "Repairing citations",
};

const STARTER_QUESTIONS = [
  "Explain the methodology used in this paper in simple language.",
  "What problem does this document attempt to solve?",
  "Summarize the important findings with citations.",
  "What are the limitations and future work mentioned?",
  "Compare the findings across the documents in this project.",
];

const INLINE_CITATIONS =
  /\s*\[\s*(?:sources?\s*|S\s*)?\d+(?:\s*[,;]\s*(?:(?:sources?\s*|S\s*)?\d+))*\s*\]/gi;

function stripInlineCitations(text: string): string {
  return text
    .replace(INLINE_CITATIONS, "")
    .replace(/\s+([.,;:!?])/g, "$1")
    .replace(/[ \t]{2,}/g, " ")
    .trim();
}

function CitationList({ citations }: { citations: Citation[] }) {
  if (citations.length === 0) return null;
  return (
    <div className="mt-3 space-y-2">
      <p className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
        Evidence / Citations
      </p>
      {citations.map((citation, index) => (
        <div
          key={`${citation.chunk_id ?? index}-${index}`}
          className="rounded-md border bg-muted/20 p-3 text-xs"
        >
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] font-semibold text-foreground">
              [{index + 1}]
            </span>
            <Badge variant={citation.verified ? "success" : "destructive"}>
              {citation.verified ? (
                <CheckCircle2 className="mr-1 size-3" />
              ) : (
                <ShieldAlert className="mr-1 size-3" />
              )}
              {citation.verified ? "verified" : "unverified"}
            </Badge>
            <span className="flex items-center gap-1 text-muted-foreground">
              <FileText className="size-3" />
              {citation.document_title ?? "Document"}
              {citation.page_no ? ` · p.${citation.page_no}` : ""}
            </span>
            {citation.document_id ? (
              <Link
                href={`/documents/${citation.document_id}`}
                className="ml-auto text-primary hover:underline"
              >
                Open
              </Link>
            ) : null}
          </div>
          <blockquote className="mt-2 border-l-2 pl-3 italic text-muted-foreground">
            “{citation.quote}”
          </blockquote>
        </div>
      ))}
    </div>
  );
}

function MessageBubble({
  message,
  streaming = false,
  citations = [],
  onSaveReport,
}: {
  message: Pick<ChatMessage, "role" | "content">;
  streaming?: boolean;
  citations?: Citation[];
  onSaveReport?: () => void;
}) {
  const isUser = message.role === "user";
  const displayContent = isUser ? message.content : stripInlineCitations(message.content);
  return (
    <div className={isUser ? "flex justify-end" : "flex justify-start"}>
      <div
        className={
          isUser
            ? "max-w-[85%] rounded-2xl bg-primary px-4 py-2.5 text-sm text-primary-foreground"
            : "max-w-[85%] rounded-2xl border bg-card px-4 py-2.5 text-sm"
        }
      >
        <p className="whitespace-pre-wrap leading-relaxed">
          {displayContent}
          {streaming ? <span className="ml-0.5 inline-block animate-pulse">▍</span> : null}
        </p>
        {!isUser ? <CitationList citations={citations} /> : null}
        {!isUser && onSaveReport ? (
          <div className="mt-2">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 px-2 text-xs"
              onClick={onSaveReport}
            >
              <FileDown className="size-3.5" />
              Save as PDF report
            </Button>
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function ChatWorkspace({ initialWorkspaceId }: { initialWorkspaceId?: string } = {}) {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState<string | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [streamText, setStreamText] = useState("");
  const [streamCitations, setStreamCitations] = useState<Citation[]>([]);
  const [loading, setLoading] = useState(true);
  const [socketBroken, setSocketBroken] = useState(false);
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [scopeIds, setScopeIds] = useState<string[]>([]);
  const [activeScope, setActiveScope] = useState<string[]>([]);

  const socketRef = useRef<WebSocket | null>(null);
  const handlerRef = useRef<(event: ChatEvent) => void>(() => undefined);

  const refreshConversations = useCallback(async () => {
    if (!workspaceId) return;
    try {
      setConversations(await listConversations(workspaceId));
    } catch {
      // Listing failures are non-fatal.
    }
  }, [workspaceId]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await me();
        const list = await listWorkspaces(profile.active_org_id);
        if (cancelled) return;
        setWorkspaces(list);
        setWorkspaceId(resolveProjectSelection(list, initialWorkspaceId));
      } catch {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [initialWorkspaceId]);

  useEffect(() => {
    if (!workspaceId) return;
    void refreshConversations();
    setConversationId(null);
    setMessages([]);
    setActiveScope([]);
    setScopeIds([]);
    setLoading(false);
    listDocuments(workspaceId, { limit: 100 })
      .then((result) => setDocuments(result.items))
      .catch(() => undefined);
  }, [workspaceId, refreshConversations]);

  const loadConversation = useCallback(async (id: string) => {
    setConversationId(id);
    setStreamText("");
    setStreamCitations([]);
    try {
      const detail = await getConversation(id);
      setMessages(detail.messages);
      setActiveScope(detail.doc_scope ?? []);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not load the chat");
    }
  }, []);

  handlerRef.current = (event: ChatEvent) => {
    if (event.type === "status") {
      setStatus(STAGE_LABEL[event.node] ?? event.node);
      return;
    }
    if (event.type === "token") {
      setStatus(null);
      setStreamText((current) => current + event.text);
      return;
    }
    if (event.type === "citations") {
      setStreamCitations(event.citations);
      return;
    }
    if (event.type === "error") {
      setSending(false);
      setStatus(null);
      toast.error(event.detail);
      return;
    }
    if (event.type === "stopped") {
      setSending(false);
      setStatus(null);
      setStreamText("");
      setStreamCitations([]);
      toast.info("Generation stopped");
      return;
    }
    if (event.type === "done") {
      setMessages((current) => [...current, event.message]);
      setStreamText("");
      setStreamCitations([]);
      setStatus(null);
      setSending(false);
      void refreshConversations();
    }
  };

  useEffect(() => {
    if (!conversationId) return;
    let closed = false;
    let socket: WebSocket | null = null;
    setSocketBroken(false);
    try {
      socket = new WebSocket(chatSocketUrl(conversationId));
    } catch {
      setSocketBroken(true);
      return;
    }
    socketRef.current = socket;
    socket.onmessage = (message) => {
      try {
        handlerRef.current(JSON.parse(message.data as string) as ChatEvent);
      } catch {
        // Ignore malformed frames.
      }
    };
    socket.onerror = () => setSocketBroken(true);
    socket.onclose = () => {
      if (!closed) setSocketBroken(true);
    };
    return () => {
      closed = true;
      socket?.close();
      socketRef.current = null;
    };
  }, [conversationId]);

  async function newConversation() {
    if (!workspaceId) return;
    try {
      const created = await createConversation(workspaceId, scopeIds);
      setConversations((current) => [created, ...current]);
      setConversationId(created.id);
      setMessages([]);
      setStreamText("");
      setStreamCitations([]);
      setActiveScope(created.doc_scope ?? scopeIds);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not start a chat");
    }
  }

  async function startWithQuestion(question: string) {
    if (!workspaceId || sending) return;
    setSending(true);
    try {
      const created = await createConversation(workspaceId, scopeIds);
      setConversations((current) => [created, ...current]);
      setConversationId(created.id);
      setActiveScope(created.doc_scope ?? scopeIds);
      setMessages([
        {
          id: `local-${Date.now()}`,
          role: "user",
          content: question,
          created_at: new Date().toISOString(),
          token_usage: {},
          citations: [],
        },
      ]);
      const response = await postMessage(created.id, question);
      setMessages((current) => [...current, response.message]);
      void refreshConversations();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not start the conversation");
    } finally {
      setSending(false);
    }
  }

  async function regenerate() {
    if (!conversationId || sending) return;
    setSending(true);
    setStreamText("");
    setStreamCitations([]);
    try {
      const response = await regenerateMessage(conversationId);
      setMessages((current) => {
        const copy = [...current];
        if (copy.length > 0 && copy[copy.length - 1]?.role === "assistant") copy.pop();
        return [...copy, response.message];
      });
      void refreshConversations();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Regenerate failed");
    } finally {
      setSending(false);
    }
  }

  async function savePdfReport(messageId: string) {
    try {
      await createReport("answer", messageId);
      toast.success("PDF report queued. Track progress in Reports.");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not create the report");
    }
  }

  function stopGeneration() {
    const socket = socketRef.current;
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ type: "stop" }));
    }
  }

  async function removeConversation(id: string) {
    if (!window.confirm("Delete this conversation?")) return;
    try {
      await deleteConversation(id);
      setConversations((current) => current.filter((item) => item.id !== id));
      if (conversationId === id) {
        setConversationId(null);
        setMessages([]);
      }
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Delete failed");
    }
  }

  async function send() {
    const content = input.trim();
    if (!content || sending) return;
    setSending(true);
    setInput("");
    setStreamText("");
    setStreamCitations([]);
    setMessages((current) => [
      ...current,
      {
        id: `local-${Date.now()}`,
        role: "user",
        content,
        created_at: new Date().toISOString(),
        token_usage: {},
        citations: [],
      },
    ]);

    const socket = socketRef.current;
    if (socket && socket.readyState === WebSocket.OPEN && !socketBroken) {
      socket.send(JSON.stringify({ content }));
      return;
    }

    if (!conversationId) {
      setSending(false);
      return;
    }
    try {
      const response = await postMessage(conversationId, content);
      setMessages((current) => [...current, response.message]);
      void refreshConversations();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Message failed");
    } finally {
      setSending(false);
    }
  }

  if (loading) {
    return <Skeleton className="h-[32rem] w-full" />;
  }

  return (
    <div className="grid min-h-[34rem] gap-4 lg:grid-cols-[18rem_1fr]">
      <Card className="hidden flex-col lg:flex">
        <div className="flex items-center gap-2 border-b p-3">
          <select
            aria-label="Project"
            className="h-8 min-w-0 flex-1 rounded-md border bg-background px-2 text-sm"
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
          <Button
            size="icon"
            variant="ghost"
            onClick={() => void newConversation()}
            aria-label="New chat"
          >
            <MessageSquarePlus className="size-4" />
          </Button>
        </div>
        <details className="border-b px-3 py-2 text-xs">
          <summary className="cursor-pointer select-none text-muted-foreground">
            Document scope: {scopeIds.length > 0 ? `${scopeIds.length} selected` : "whole project"}
          </summary>
          <div className="mt-2 max-h-32 space-y-1 overflow-y-auto">
            {documents.length === 0 ? (
              <p className="text-muted-foreground">No documents in this project.</p>
            ) : (
              documents.map((document) => (
                <label key={document.id} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={scopeIds.includes(document.id)}
                    onChange={() =>
                      setScopeIds((current) =>
                        current.includes(document.id)
                          ? current.filter((item) => item !== document.id)
                          : [...current, document.id],
                      )
                    }
                  />
                  <span className="truncate">{document.title}</span>
                </label>
              ))
            )}
          </div>
          <p className="mt-1 text-[10px] text-muted-foreground">
            Applies to new conversations only.
          </p>
        </details>
        <div className="flex-1 space-y-1 overflow-y-auto p-2">
          {conversations.length === 0 ? (
            <p className="px-2 py-6 text-center text-xs text-muted-foreground">
              No conversations yet.
            </p>
          ) : (
            conversations.map((conversation) => (
              <div
                key={conversation.id}
                className={
                  conversation.id === conversationId
                    ? "group flex items-center gap-1 rounded-md bg-muted px-2 py-1.5"
                    : "group flex items-center gap-1 rounded-md px-2 py-1.5 hover:bg-muted/60"
                }
              >
                <button
                  type="button"
                  className="min-w-0 flex-1 truncate text-left text-sm"
                  onClick={() => void loadConversation(conversation.id)}
                >
                  {conversation.title}
                </button>
                <button
                  type="button"
                  aria-label="Delete conversation"
                  className="opacity-0 transition-opacity group-hover:opacity-100"
                  onClick={() => void removeConversation(conversation.id)}
                >
                  <Trash2 className="size-3.5 text-muted-foreground" />
                </button>
              </div>
            ))
          )}
        </div>
        <div className="border-t p-3">
          <Button
            className="w-full"
            size="sm"
            onClick={() => void newConversation()}
            disabled={!workspaceId}
          >
            <MessageSquarePlus className="size-4" />
            New conversation
          </Button>
        </div>
      </Card>

      <Card className="flex flex-col">
        <div className="flex items-center gap-2 border-b px-4 py-2.5">
          <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Project
          </span>
          <select
            aria-label="Project"
            className="h-8 min-w-0 flex-1 rounded-md border bg-background px-2 text-sm"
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
        </div>
        <CardContent className="flex flex-1 flex-col gap-3 p-4">
          {!conversationId ? (
            <div className="flex flex-1 flex-col items-center justify-center gap-6">
              <EmptyState
                icon={Sparkles}
                title="Start a study conversation"
                description="Ask about one document or the whole project. Every answer cites the exact page and quote, verified against the source."
                action={
                  <Button size="sm" onClick={() => void newConversation()} disabled={!workspaceId}>
                    <MessageSquarePlus className="size-4" />
                    New conversation
                  </Button>
                }
              />
              <div className="w-full max-w-xl space-y-2">
                <p className="text-center text-xs font-medium text-muted-foreground">
                  Or start with a question
                </p>
                <div className="flex flex-wrap justify-center gap-2">
                  {STARTER_QUESTIONS.map((question) => (
                    <button
                      key={question}
                      type="button"
                      disabled={!workspaceId || sending}
                      onClick={() => void startWithQuestion(question)}
                      className="max-w-full rounded-full border px-3 py-1.5 text-left text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-50"
                    >
                      {question}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <>
              <div className="flex-1 space-y-3 overflow-y-auto pr-1">
                {socketBroken ? (
                  <p className="rounded-md border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-700 dark:text-amber-400">
                    Live streaming unavailable; falling back to request/response.
                  </p>
                ) : null}
                {activeScope.length > 0 ? (
                  <p className="text-xs text-muted-foreground">
                    <Badge variant="muted">Scoped to {activeScope.length} document(s)</Badge>
                  </p>
                ) : null}
                {messages.map((message) => (
                  <MessageBubble
                    key={message.id}
                    message={message}
                    citations={message.citations}
                    onSaveReport={
                      message.role === "assistant" && !message.id.startsWith("local-")
                        ? () => void savePdfReport(message.id)
                        : undefined
                    }
                  />
                ))}
                {streamText ? (
                  <MessageBubble
                    message={{ role: "assistant", content: streamText }}
                    streaming
                    citations={streamCitations}
                  />
                ) : null}
                {status ? (
                  <p className="flex items-center gap-2 text-xs text-muted-foreground">
                    <Loader2 className="size-3 animate-spin" />
                    {status}…
                  </p>
                ) : null}
                {messages.length > 0 &&
                messages[messages.length - 1]?.role === "assistant" &&
                !sending &&
                !status ? (
                  <div className="flex justify-start">
                    <Button variant="ghost" size="sm" onClick={() => void regenerate()}>
                      <RotateCcw className="size-3.5" />
                      Regenerate
                    </Button>
                  </div>
                ) : null}
              </div>

              <form
                className="flex items-center gap-2 border-t pt-3"
                onSubmit={(event) => {
                  event.preventDefault();
                  void send();
                }}
              >
                <Input
                  placeholder="Ask your documents, e.g. Explain the methodology in simpler language…"
                  value={input}
                  onChange={(event) => setInput(event.target.value)}
                  disabled={sending}
                />
                {sending && socketRef.current?.readyState === WebSocket.OPEN ? (
                  <Button type="button" size="sm" variant="outline" onClick={stopGeneration}>
                    <Square className="size-4" />
                    Stop
                  </Button>
                ) : (
                  <Button type="submit" size="sm" disabled={sending || !input.trim()}>
                    {sending ? (
                      <Loader2 className="size-4 animate-spin" />
                    ) : (
                      <Send className="size-4" />
                    )}
                    Send
                  </Button>
                )}
              </form>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
