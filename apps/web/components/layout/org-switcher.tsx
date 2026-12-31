"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Building2, Check, ChevronsUpDown, Plus } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { me, switchOrganization } from "@/lib/auth/client";
import type { MeResponse } from "@/lib/auth/types";

export function OrgSwitcher() {
  const router = useRouter();
  const [profile, setProfile] = useState<MeResponse | null>(null);
  const [switching, setSwitching] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    me()
      .then((data) => {
        if (!cancelled) setProfile(data);
      })
      .catch(() => {
        // Unauthenticated; nothing to show.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const active = profile?.memberships.find(
    (membership) => membership.org_id === profile?.active_org_id,
  );

  async function onSwitch(orgId: string) {
    if (orgId === profile?.active_org_id) return;
    setSwitching(orgId);
    try {
      await switchOrganization(orgId);
      toast.success("Study space switched");
      router.refresh();
      window.location.reload();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not switch organization");
    } finally {
      setSwitching(null);
    }
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" size="sm" className="gap-2">
          <Building2 className="size-4" />
          <span className="max-w-[9rem] truncate">{active?.org_name ?? "No study space"}</span>
          <ChevronsUpDown className="size-3.5 opacity-60" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-64">
        <DropdownMenuLabel>Study spaces</DropdownMenuLabel>
        {profile?.memberships.map((membership) => (
          <DropdownMenuItem
            key={membership.org_id}
            disabled={switching !== null}
            onSelect={(event) => {
              event.preventDefault();
              void onSwitch(membership.org_id);
            }}
            className="justify-between"
          >
            <span className="flex items-center gap-2">
              <span className="flex size-5 items-center justify-center rounded bg-muted text-[10px] font-semibold uppercase">
                {membership.org_name.slice(0, 2)}
              </span>
              <span className="truncate">{membership.org_name}</span>
            </span>
            <span className="flex items-center gap-1 text-xs text-muted-foreground">
              {membership.role}
              {membership.org_id === profile?.active_org_id ? <Check className="size-4" /> : null}
            </span>
          </DropdownMenuItem>
        ))}
        {profile && profile.memberships.length === 0 ? (
          <DropdownMenuItem disabled>No memberships</DropdownMenuItem>
        ) : null}
        <DropdownMenuSeparator />
        <DropdownMenuItem disabled>
          <Plus className="size-4" />
          Invite classmates from Account settings
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
