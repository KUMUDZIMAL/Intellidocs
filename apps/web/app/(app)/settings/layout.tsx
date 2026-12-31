"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";
import { PageHeader } from "@/components/layout/page-header";

const tabs = [
  { title: "Profile", href: "/settings/profile" as const },
  { title: "Account", href: "/settings/organization" as const },
];

export default function SettingsLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description="Your profile, study space and project preferences."
      />
      <nav className="flex gap-1 overflow-x-auto border-b pb-2" aria-label="Settings sections">
        {tabs.map((tab) => (
          <Link
            key={tab.href}
            href={tab.href}
            className={cn(
              "rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
              pathname === tab.href
                ? "bg-muted text-foreground"
                : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
            )}
          >
            {tab.title}
          </Link>
        ))}
      </nav>
      {children}
    </div>
  );
}
