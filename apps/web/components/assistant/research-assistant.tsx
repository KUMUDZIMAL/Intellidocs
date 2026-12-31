"use client";

import { useEffect, useState } from "react";
import { MessagesSquare, Search } from "lucide-react";

import { ChatWorkspace } from "@/components/chat/chat-workspace";
import { SearchPanel } from "@/components/search/search-panel";
import { cn } from "@/lib/utils";

type Tab = "chat" | "search";

export function ResearchAssistant() {
  const [tab, setTab] = useState<Tab>("chat");
  const [projectId, setProjectId] = useState<string | undefined>(undefined);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setTab(params.get("tab") === "search" ? "search" : "chat");
    setProjectId(params.get("project") || undefined);
  }, []);

  return (
    <div className="space-y-4">
      <div
        className="flex w-fit gap-1 rounded-lg border bg-muted/30 p-1"
        role="tablist"
        aria-label="Assistant modes"
      >
        <button
          type="button"
          role="tab"
          aria-selected={tab === "chat"}
          onClick={() => setTab("chat")}
          className={cn(
            "flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
            tab === "chat"
              ? "bg-background text-foreground shadow-sm"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          <MessagesSquare className="size-4" />
          Ask AI (Chat)
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "search"}
          onClick={() => setTab("search")}
          className={cn(
            "flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
            tab === "search"
              ? "bg-background text-foreground shadow-sm"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          <Search className="size-4" />
          Search Evidence
        </button>
      </div>

      {tab === "chat" ? (
        <ChatWorkspace initialWorkspaceId={projectId} />
      ) : (
        <SearchPanel initialWorkspaceId={projectId} />
      )}
    </div>
  );
}
