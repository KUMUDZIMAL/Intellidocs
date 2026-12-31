# IntelliDocs Design System (Phase 2)

## Principles

1. **Evidence-first UI** — every AI claim must have a visible citation affordance.
2. **Calm density** — enterprise tables and dashboards without visual noise.
3. **Accessible by default** — focus-visible rings, skip link, semantic landmarks, AA contrast.
4. **Honest state** — features that are not built yet are visibly disabled with a phase hint;
   never fake success.

## Tokens

Defined as HSL CSS variables in `app/globals.css`, consumed by `tailwind.config.ts`.

| Token | Light | Dark | Usage |
| --- | --- | --- | --- |
| `--background` | white | `222 47% 7%` | page |
| `--foreground` | slate-900 | slate-50 | text |
| `--primary` | blue-600 | blue-500 | actions, active nav |
| `--muted` | slate-100 | slate-800 | surfaces, disabled |
| `--destructive` | red-600 | red-800 | errors |
| `--border` | slate-200 | slate-800 | hairlines |
| `--radius` | 0.625rem | — | cards, inputs |

Semantic extras: emerald = success/grounded, amber = degraded/warning. No other hues.

## Typography

- Single sans stack (system UI). No webfont dependency — builds offline and in Docker.
- Scale: `text-xs` metadata, `text-sm` body/table, `text-2xl` page title, `text-4xl→6xl` marketing.
- Tracking: tight on headings, wide uppercase for stat labels.

## Primitives (`components/ui`)

`button`, `input`, `textarea`, `label`, `card`, `badge`, `alert`, `separator`, `skeleton`,
`progress`, `tabs`, `table`, `dialog`, `sheet`, `dropdown-menu`, `select`, `switch`, `tooltip`,
`avatar`, `sonner`.

Variants are defined with `cva` and composed through `cn()` (`clsx` + `tailwind-merge`).

## Composites (`components/layout`)

| Component | Purpose |
| --- | --- |
| `Logo` | inline SVG mark + wordmark |
| `AppSidebar` / `MobileNav` | primary/secondary navigation, phase-aware disabled items |
| `AppTopbar` | org switcher, search placeholder, theme toggle, user menu |
| `OrgSwitcher` | tenant switcher (mock until Phase 13) |
| `UserMenu` | profile/org/billing/sign-out |
| `ThemeToggle` | light / dark / system |
| `PageHeader` | title, description, actions |
| `StatCard` | KPI with trend badge |
| `EmptyState` / `ErrorState` | consistent zero and failure states |

## Data visualisation

`components/charts/usage-activity-chart.tsx` — Recharts area chart, client-only, colors from
CSS variables so it follows the theme. Dashboard only. Charts must always be labelled with their
data source; sample data is badged "Sample data".

## Route map (Phase 2)

| Route | Group | State |
| --- | --- | --- |
| `/` | marketing | static |
| `/pricing` | marketing | static |
| `/login`, `/register` | auth | static, forms disabled |
| `/dashboard` | app | static sample data |
| `/documents` | app | empty library |
| `/chat` | app | empty workspace |
| `/settings/{profile,organization,billing}` | app | read-only placeholders |
| `/health` | app | live API probe |

## Rules for later phases

- New screen = `PageHeader` + consistent card grid.
- Do not introduce a second component library; extend Shadcn primitives.
- Disabled features must state the phase in helper text or tooltip.
- Server components by default; add `"use client"` only for state/interactivity.
