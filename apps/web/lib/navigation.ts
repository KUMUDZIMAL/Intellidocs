import {
  BarChart3,
  BookOpen,
  FileText,
  FolderKanban,
  GitCompareArrows,
  LayoutDashboard,
  ScanText,
  Settings,
  Sparkles,
  type LucideIcon,
} from "lucide-react";

export type NavItem = {
  title: string;
  href: string;
  icon: LucideIcon;
  disabled?: boolean;
};

export const primaryNav: NavItem[] = [
  { title: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { title: "My Projects", href: "/projects", icon: FolderKanban },
  { title: "Document Library", href: "/documents", icon: FileText },
  { title: "AI Research Assistant", href: "/assistant", icon: Sparkles },
  { title: "Compare Documents", href: "/compare", icon: GitCompareArrows },
  { title: "Information Extraction", href: "/extract", icon: ScanText },
  { title: "Reports", href: "/reports", icon: BookOpen },
];

export const secondaryNav: NavItem[] = [
  { title: "Search Analytics", href: "/analytics", icon: BarChart3 },
  { title: "Settings", href: "/settings/profile", icon: Settings },
];

export const marketingNav = [{ title: "Overview", href: "/" }];
