import Link from "next/link";
import { Sparkles } from "lucide-react";

import { Logo } from "@/components/layout/logo";
import { MobileNav } from "@/components/layout/mobile-nav";
import { OrgSwitcher } from "@/components/layout/org-switcher";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { UserMenu } from "@/components/layout/user-menu";
import { Button } from "@/components/ui/button";

export function AppTopbar() {
  return (
    <header className="flex h-14 items-center gap-3 border-b bg-background px-4">
      <MobileNav />
      <div className="hidden lg:block">
        <Logo />
      </div>
      <OrgSwitcher />
      <div className="ml-auto flex items-center gap-2">
        <Button asChild variant="outline" size="sm" className="hidden sm:inline-flex">
          <Link href="/assistant">
            <Sparkles className="size-4" />
            Ask your documents
          </Link>
        </Button>
        <ThemeToggle />
        <UserMenu />
      </div>
    </header>
  );
}
