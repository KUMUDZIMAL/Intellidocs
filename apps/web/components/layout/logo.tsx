import { cn } from "@/lib/utils";

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("flex items-center gap-2", className)}>
      <span className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-sm">
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="size-4"
          aria-hidden="true"
        >
          <path d="M14 3v5h5" />
          <path d="M9 21V9l6 3v9" />
          <path d="M5 21h14" />
        </svg>
      </span>
      <span className="text-sm font-semibold tracking-tight">IntelliDocs</span>
    </span>
  );
}
