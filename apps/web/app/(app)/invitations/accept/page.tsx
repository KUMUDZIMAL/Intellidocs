import type { Metadata } from "next";
import { Suspense } from "react";

import { AcceptInvitationPanel } from "@/components/organizations/accept-invitation-panel";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = { title: "Accept invitation" };

export default function AcceptInvitationPage() {
  return (
    <Suspense fallback={<Skeleton className="mx-auto h-64 w-full max-w-md" />}>
      <AcceptInvitationPanel />
    </Suspense>
  );
}
