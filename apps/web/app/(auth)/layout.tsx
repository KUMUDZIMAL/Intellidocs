import Link from "next/link";
import { ArrowLeft, ShieldCheck } from "lucide-react";

import { Logo } from "@/components/layout/logo";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="relative hidden flex-col justify-between bg-muted/30 p-10 lg:flex">
        <Link href="/" className="inline-flex items-center gap-2 text-sm text-muted-foreground">
          <ArrowLeft className="size-4" />
          Back to site
        </Link>
        <div className="max-w-md space-y-4">
          <h2 className="text-3xl font-semibold tracking-tight">Academic document intelligence</h2>
          <p className="text-muted-foreground">
            IntelliDocs keeps source evidence attached to every claim, so your study notes,
            literature review and project drafts stay grounded in the documents you uploaded.
          </p>
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <ShieldCheck className="size-4 text-emerald-500" />
            Private project storage · citation-checked answers
          </div>
        </div>
        <Logo />
      </div>
      <div className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">{children}</div>
      </div>
    </div>
  );
}
