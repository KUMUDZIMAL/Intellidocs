"use client";

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

type HighlightedTextProps = {
  text: string;
  phrases?: string[];
  keywords?: string[];
  className?: string;
};

/** Renders text with the given phrases/keywords wrapped in <mark>. */
export function HighlightedText({
  text,
  phrases = [],
  keywords = [],
  className,
}: HighlightedTextProps) {
  const terms = Array.from(
    new Set([...phrases, ...keywords].map((term) => term.trim()).filter((term) => term.length > 1)),
  )
    .sort((a, b) => b.length - a.length)
    .slice(0, 24);

  if (terms.length === 0 || !text) {
    return <span className={className}>{text}</span>;
  }

  const pattern = new RegExp(`(${terms.map(escapeRegExp).join("|")})`, "gi");
  const parts = text.split(pattern);

  return (
    <span className={className}>
      {parts.map((part, index) =>
        index % 2 === 1 ? (
          <mark
            key={`${index}-${part}`}
            className="rounded bg-amber-300/30 px-0.5 text-foreground dark:bg-amber-400/25"
          >
            {part}
          </mark>
        ) : (
          part
        ),
      )}
    </span>
  );
}
