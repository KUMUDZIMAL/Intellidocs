"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";
import { primaryNav, secondaryNav, type NavItem } from "@/lib/navigation";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

function isActive(pathname: string, href: string): boolean {
  if (href === "/dashboard") return pathname === href;
  return pathname === href || pathname.startsWith(`${href}/`);
}

function NavLink({ item, active }: { item: NavItem; active: boolean }) {
  const Icon = item.icon;
  const className = cn(
    "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
    active
      ? "bg-primary/10 text-primary"
      : "text-muted-foreground hover:bg-muted hover:text-foreground",
    item.disabled && "pointer-events-none opacity-50",
  );

  if (item.disabled) {
    return (
      <Tooltip>
        <TooltipTrigger asChild>
          <span className={className} aria-disabled="true">
            <Icon className="size-4" />
            {item.title}
          </span>
        </TooltipTrigger>
        <TooltipContent>Coming soon</TooltipContent>
      </Tooltip>
    );
  }

  return (
    <Link href={item.href} className={className} aria-current={active ? "page" : undefined}>
      <Icon className="size-4 shrink-0" />
      <span className="truncate">{item.title}</span>
    </Link>
  );
}

export function AppSidebar() {
  const pathname = usePathname();

  return (
    <aside className="hidden w-64 shrink-0 flex-col border-r bg-muted/20 lg:flex">
      <div className="flex h-14 items-center border-b px-4">
        <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
          Study Workspace
        </span>
      </div>
      <nav className="flex flex-1 flex-col gap-1 p-3" aria-label="Primary">
        {primaryNav.map((item) => (
          <NavLink key={item.title} item={item} active={isActive(pathname, item.href)} />
        ))}
      </nav>
      <nav className="flex flex-col gap-1 border-t p-3" aria-label="Secondary">
        {secondaryNav.map((item) => (
          <NavLink key={item.title} item={item} active={isActive(pathname, item.href)} />
        ))}
      </nav>
      <div className="border-t p-4">
        <p className="text-xs leading-relaxed text-muted-foreground">
          Organise study material into projects. Every answer, comparison and report stays tied to
          its sources.
        </p>
      </div>
    </aside>
  );
}
