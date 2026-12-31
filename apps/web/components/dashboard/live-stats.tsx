"use client";

import { useEffect, useState } from "react";
import { Database, FileText, HardDrive, MessagesSquare } from "lucide-react";
import { toast } from "sonner";

import { StatCard } from "@/components/layout/stat-card";
import { me } from "@/lib/auth/client";
import { formatBytes, getStorageUsage, listDocuments } from "@/lib/documents/client";
import { listWorkspaces } from "@/lib/organizations/client";

type Live = {
  documents: number;
  storage: number;
  limit: number;
};

export function LiveStats() {
  const [live, setLive] = useState<Live | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await me();
        const workspaces = await listWorkspaces(profile.active_org_id);
        const [usage, docs] = await Promise.all([
          getStorageUsage(profile.active_org_id),
          workspaces[0]
            ? listDocuments(workspaces[0].id, { limit: 1 })
            : Promise.resolve({ total: 0 }),
        ]);
        if (!cancelled) {
          setLive({
            documents: docs.total,
            storage: usage.used_bytes,
            limit: usage.limit_bytes,
          });
        }
      } catch {
        if (!cancelled) toast.error("Could not load usage");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <StatCard
        label="Documents"
        value={live ? String(live.documents) : "—"}
        hint="Across the active workspace"
        icon={FileText}
      />
      <StatCard label="Queries" value="0" hint="Chat unlocks in Phase 9" icon={MessagesSquare} />
      <StatCard label="Tokens used" value="0" hint="of 100k free plan" icon={Database} />
      <StatCard
        label="Storage"
        value={live ? formatBytes(live.storage) : "—"}
        hint={live ? `of ${formatBytes(live.limit)} plan limit` : "Loading…"}
        icon={HardDrive}
      />
    </section>
  );
}
