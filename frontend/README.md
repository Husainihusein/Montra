# Montra frontend

The Montra monitoring dashboard: React, TypeScript and Vite, styled with
Tailwind CSS v4 and shadcn/ui, charts with Recharts, data with TanStack Query.

```bash
npm install
npm run dev         # http://localhost:5173 (expects the backend on 127.0.0.1:8000)
npm test            # Vitest + React Testing Library
npm run typecheck   # TypeScript
npm run lint        # ESLint
npm run build       # production build into dist/
```

In Docker, `Dockerfile` builds the app and serves `dist/` with Nginx on port 8080
(`nginx.conf` also forwards `/api/` to the backend container); run it with
`docker compose up -d --build` from the repository root, see the main README.

## Structure

| Path | Purpose |
|------|---------|
| `src/api/` | `types.ts` mirrors the backend response models (hand-written; `src/test/investigation-fixture.ts`, a trimmed real response, keeps the investigation types aligned); `client.ts` wraps `fetch` (`getJson`, `postJson`, `ApiError` with 422 field errors, `NetworkError`); `metrics.ts`, `thresholds.ts`, `investigations.ts`, `guidance.ts` and `lessons.ts` have one function per endpoint |
| `src/hooks/use-metrics.ts` | TanStack Query hooks: default host, latest snapshot, history (polling) |
| `src/hooks/use-investigations.ts` | Investigation list, one investigation (cached for good: it never changes) and creation (never retried; refreshes the history) |
| `src/hooks/use-guidance.ts`, `src/hooks/use-lessons.ts` | Guidance for one finding and lessons (stored content: cached, not polled) |
| `src/hooks/use-thresholds.ts` | Health thresholds from `GET /api/v1/thresholds`: fetched once; retried every 10 s while failing |
| `src/lib/` | Formatting, status helpers (threshold values come from the backend), chart data with gap detection, the shared `QueryClient` |
| `src/app/` | React Router routes (`routes.tsx`: `/`, `/investigations`, `/investigations/:id`, `/learn`, `/learn/:key`, not found), `AppShell` (header navigation and theme), a placeholder for `/learn` (no lesson index yet) and the not-found page |
| `src/components/dashboard/` | `Dashboard`, `DashboardToolbar` (time range, refresh interval, connection status), `Panel`, `StatTile`, `TimeSeriesChart`, `HostSummary`, `RecentSamplesTable`, loading/empty/unreachable states |
| `src/lib/investigation-options.ts`, `src/lib/time-window.ts` | Form choices (scopes, window lengths) and local-time conversion/formatting for investigation windows |
| `src/lib/investigation-status.ts` | Investigation status vocabulary (Critical, Warning, Info, OK, Unknown) and `worstStatus` |
| `src/components/investigations/` | `InvestigationsPage` (`/investigations`, loaded on first visit): `NewInvestigationForm` (host, scope, window, end time; client and backend validation; uncertain outcomes point to the history), `InvestigationHistory`, `StatusCounts`; `StatusBadge` (icon plus visible label; `showDescription` adds the meaning as visible text) and `StatusLegend` (every status with its meaning) |
| `src/components/investigations/finding-detail.tsx` | One finding: the five guided stages (Understand open; the rest collapsed; Expand all) and Technical evidence; Resolve is hidden for ok findings |
| `src/components/guidance/` | `GuidedStage`, stage contents, `CommandCard` (copy button only for read-only lesson commands; placeholders filled from the finding or marked as examples), `ActionCard` (examples are never copyable), loading and fallback states |
| `src/lib/guidance.ts`, `src/lib/guidance-preferences.ts`, `src/lib/commands.ts` | Which stages show, the two remembered preferences (`localStorage`: expand all, technical evidence open), placeholder filling |
| `src/components/learn/lesson-page.tsx` | `/learn/:key`: one lesson (latest version) with terms, commands and related lessons; not-found state |
| `src/components/theme/` | `ThemeProvider`, `useTheme`, `ThemeToggle` |
| `src/components/ui/` | shadcn/ui components (generated; edit with care) |
| `src/index.css` | Tailwind setup and all theme tokens |

## Theme

All colours are semantic CSS variables in `src/index.css`: `:root` holds light
values, `.dark` holds dark values, and `@theme inline` exposes them as Tailwind
classes (`bg-panel`, `text-muted-foreground`, `text-status-critical`, ...).
Components use only these names. Switching theme toggles the `dark` class on
`<html>`; the choice (light / dark / system) is saved in `localStorage` under
`montra-theme`, and an inline script in `index.html` applies it before the
first paint.

Chart series use `--chart-1` (blue) and `--chart-2` (orange), validated as a
colourblind-safe pair on both panel surfaces. Status colours
(`--status-ok/warning/critical`) are reserved for health and always appear
with an icon and a text label.

Investigation badges use their own tokens: `--status-info` (indigo, distinct
from the chart blue), `--status-unknown` (neutral grey), and
`--status-ok-strong` / `--status-warning-strong`, darker in light mode because
the dashboard's ok and warning fall below 3:1 there. A test re-measures them:
icons at least 3:1 and badge text at least 4.5:1 on every surface, both themes.
