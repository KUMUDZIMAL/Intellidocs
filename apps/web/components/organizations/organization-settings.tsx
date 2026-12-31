"use client";

import { useCallback, useEffect, useState } from "react";
import { Building2, Loader2, Mail, Plus, Trash2, UserPlus } from "lucide-react";
import { toast } from "sonner";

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
import { Separator } from "@/components/ui/separator";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { me } from "@/lib/auth/client";
import {
  createWorkspace,
  getOrganization,
  inviteMember,
  listInvitations,
  listMembers,
  listWorkspaces,
  removeMember,
  revokeInvitation,
  updateMemberRole,
  updateOrganization,
  type Invitation,
  type Member,
  type Organization,
  type Workspace,
} from "@/lib/organizations/client";

export function OrganizationSettings() {
  const [orgId, setOrgId] = useState<string | null>(null);
  const [organization, setOrganization] = useState<Organization | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [myRole, setMyRole] = useState<"owner" | "admin" | "member">("member");
  const [name, setName] = useState("");
  const [workspaceName, setWorkspaceName] = useState("");
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<"member" | "admin">("member");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  const canManage = myRole === "owner" || myRole === "admin";
  const isOwner = myRole === "owner";

  const refresh = useCallback(async () => {
    if (!orgId) return;
    const [org, memberRows, invitationRows, workspaceRows] = await Promise.all([
      getOrganization(orgId),
      listMembers(orgId),
      canManage ? listInvitations(orgId).catch(() => []) : Promise.resolve([]),
      listWorkspaces(orgId),
    ]);
    setOrganization(org);
    setName(org.name);
    setMembers(memberRows);
    setInvitations(invitationRows);
    setWorkspaces(workspaceRows);
  }, [orgId, canManage]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await me();
        if (cancelled) return;
        setOrgId(profile.active_org_id);
        const mine = profile.memberships.find(
          (membership) => membership.org_id === profile.active_org_id,
        );
        if (mine) setMyRole(mine.role);
      } catch {
        toast.error("Could not load the organization");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (orgId) void refresh().catch(() => toast.error("Could not load organization"));
  }, [orgId, refresh]);

  async function saveName() {
    if (!orgId || !organization || name.trim() === organization.name) return;
    setBusy(true);
    try {
      await updateOrganization(orgId, name.trim());
      toast.success("Study space updated");
      await refresh();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Update failed");
    } finally {
      setBusy(false);
    }
  }

  async function sendInvite() {
    if (!orgId) return;
    setBusy(true);
    try {
      await inviteMember(orgId, inviteEmail.trim(), inviteRole);
      toast.success("Invitation sent. In development the link is logged by the API.");
      setInviteOpen(false);
      setInviteEmail("");
      await refresh();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Invite failed");
    } finally {
      setBusy(false);
    }
  }

  async function changeRole(member: Member, role: "admin" | "member") {
    if (!orgId) return;
    try {
      await updateMemberRole(orgId, member.user_id, role);
      toast.success(`${member.name} is now ${role}`);
      await refresh();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Role change failed");
    }
  }

  async function kick(member: Member) {
    if (!orgId || !window.confirm(`Remove ${member.email}?`)) return;
    try {
      await removeMember(orgId, member.user_id);
      toast.success("Member removed");
      await refresh();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Remove failed");
    }
  }

  async function addWorkspace() {
    if (!orgId || !workspaceName.trim()) return;
    try {
      await createWorkspace(orgId, workspaceName.trim());
      setWorkspaceName("");
      toast.success("Project created");
      await refresh();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Create failed");
    }
  }

  async function revoke(invitation: Invitation) {
    if (!orgId) return;
    try {
      await revokeInvitation(orgId, invitation.id);
      toast.success("Invitation revoked");
      await refresh();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Revoke failed");
    }
  }

  if (loading) {
    return <p className="text-sm text-muted-foreground">Loading organization…</p>;
  }
  if (!organization || !orgId) {
    return <p className="text-sm text-muted-foreground">No organization available.</p>;
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="flex-row items-center gap-3 space-y-0">
          <span className="flex size-10 items-center justify-center rounded-md bg-primary/10 text-primary">
            <Building2 className="size-5" />
          </span>
          <div>
            <CardTitle>{organization.name}</CardTitle>
            <CardDescription className="flex items-center gap-2">
              <span className="font-mono text-xs">{organization.slug}</span>
              <Badge variant={isOwner ? "default" : "muted"}>{myRole}</Badge>
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="org-name">Study space name</Label>
              <Input
                id="org-name"
                value={name}
                disabled={!canManage || busy}
                onChange={(event) => setName(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="org-slug">Study space handle</Label>
              <Input id="org-slug" value={organization.slug} disabled />
            </div>
          </div>
          {canManage ? (
            <div className="flex justify-end">
              <Button size="sm" onClick={() => void saveName()} disabled={busy}>
                Save changes
              </Button>
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">
              Only owners and admins can edit the study space.
            </p>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle className="text-base">Members</CardTitle>
              <CardDescription>Owner, admin and member roles.</CardDescription>
            </div>
            {canManage ? (
              <Button size="sm" variant="outline" onClick={() => setInviteOpen(true)}>
                <UserPlus className="size-4" />
                Invite
              </Button>
            ) : null}
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Member</TableHead>
                  <TableHead>Role</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {members.map((member) => (
                  <TableRow key={member.user_id}>
                    <TableCell>
                      <div className="space-y-0.5">
                        <p className="font-medium">{member.name}</p>
                        <p className="text-xs text-muted-foreground">{member.email}</p>
                      </div>
                    </TableCell>
                    <TableCell>
                      {isOwner && member.role !== "owner" ? (
                        <select
                          aria-label={`Role for ${member.email}`}
                          className="h-8 rounded-md border bg-background px-2 text-sm"
                          value={member.role}
                          onChange={(event) =>
                            void changeRole(member, event.target.value as "admin" | "member")
                          }
                        >
                          <option value="member">member</option>
                          <option value="admin">admin</option>
                        </select>
                      ) : (
                        <Badge variant={member.role === "owner" ? "default" : "muted"}>
                          {member.role}
                        </Badge>
                      )}
                    </TableCell>
                    <TableCell>
                      <Badge variant="success">{member.status}</Badge>
                    </TableCell>
                    <TableCell className="text-right">
                      {canManage && member.role !== "owner" ? (
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Remove ${member.email}`}
                          onClick={() => void kick(member)}
                        >
                          <Trash2 className="size-4 text-destructive" />
                        </Button>
                      ) : null}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Projects</CardTitle>
              <CardDescription>
                Study projects inside this space. Create and edit details from My Projects.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <ul className="space-y-2 text-sm">
                {workspaces.map((workspace) => (
                  <li
                    key={workspace.id}
                    className="flex items-center justify-between rounded-md border px-3 py-2"
                  >
                    <span>{workspace.name}</span>
                    <Badge variant="muted">{workspace.id.slice(0, 6)}</Badge>
                  </li>
                ))}
              </ul>
              {canManage ? (
                <div className="flex gap-2">
                  <Input
                    placeholder="New project"
                    value={workspaceName}
                    onChange={(event) => setWorkspaceName(event.target.value)}
                  />
                  <Button
                    size="icon"
                    onClick={() => void addWorkspace()}
                    aria-label="Create project"
                  >
                    <Plus className="size-4" />
                  </Button>
                </div>
              ) : null}
            </CardContent>
          </Card>

          {canManage ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Pending invitations</CardTitle>
                <CardDescription>Expire after 7 days.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-sm">
                {invitations.length === 0 ? (
                  <p className="text-muted-foreground">No pending invitations.</p>
                ) : (
                  invitations.map((invitation) => (
                    <div
                      key={invitation.id}
                      className="flex items-center justify-between gap-2 rounded-md border px-3 py-2"
                    >
                      <div className="min-w-0">
                        <p className="truncate">{invitation.email}</p>
                        <p className="text-xs text-muted-foreground">{invitation.role}</p>
                      </div>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Revoke invitation for ${invitation.email}`}
                        onClick={() => void revoke(invitation)}
                      >
                        <Trash2 className="size-4 text-destructive" />
                      </Button>
                    </div>
                  ))
                )}
                <Separator />
                <p className="flex items-center gap-2 text-xs text-muted-foreground">
                  <Mail className="size-3.5" />
                  Emails are logged by the API in development.
                </p>
              </CardContent>
            </Card>
          ) : null}
        </div>
      </div>

      <Dialog open={inviteOpen} onOpenChange={setInviteOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Invite a teammate</DialogTitle>
            <DialogDescription>
              They receive a single-use link. Ownership stays with the current owner.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="invite-email">Email</Label>
              <Input
                id="invite-email"
                type="email"
                value={inviteEmail}
                onChange={(event) => setInviteEmail(event.target.value)}
                placeholder="teammate@firm.com"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="invite-role">Role</Label>
              <select
                id="invite-role"
                className="h-9 w-full rounded-md border bg-background px-3 text-sm"
                value={inviteRole}
                onChange={(event) => setInviteRole(event.target.value as "member" | "admin")}
              >
                <option value="member">member</option>
                <option value="admin">admin</option>
              </select>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setInviteOpen(false)} disabled={busy}>
              Cancel
            </Button>
            <Button onClick={() => void sendInvite()} disabled={busy || !inviteEmail}>
              {busy ? <Loader2 className="size-4 animate-spin" /> : null}
              Send invitation
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
