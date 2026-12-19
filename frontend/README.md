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

## Structure

| Path | Purpose |
|------|---------|
| `src/api/` | `types.ts` mirrors the backend response models (hand-written; `src/test/investigation-fixture.ts`, a trimmed real response, keeps the investigation types aligned); `client.ts` wraps `fetch` (`getJson`, `postJson`, `ApiError` with 422 field errors, `NetworkError`); `metrics.ts`, `thresholds.ts` and `investigations.ts` have one function per endpoint |
| `src/hooks/use-metrics.ts` | TanStack Query hooks: default host, latest snapshot, history (polling) |
| `src/hooks/use-investigations.ts` | Investigation list, one investigation (cached for good: it never changes) and creation (never retried; refreshes the history) |
| `src/hooks/use-thresholds.ts` | Health thresholds from `GET /api/v1/thresholds`: fetched once; retried every 10 s while failing |
| `src/lib/` | Formatting, status helpers (threshold values come from the backend), chart data with gap detection, the shared `QueryClient` |
| `src/app/` | React Router routes (`routes.tsx`: `/`, `/investigations`, `/investigations/:id`, `/learn`, `/learn/:key`, not found), `AppShell` (header navigation and theme), placeholders for pages still to be built |
| `src/components/dashboard/` | `Dashboard`, `DashboardToolbar` (time range, refresh interval, connection status), `Panel`, `StatTile`, `TimeSeriesChart`, `HostSummary`, `RecentSamplesTable`, loading/empty/unreachable states |
| `src/lib/investigation-options.ts`, `src/lib/time-window.ts` | Form choices (scopes, window lengths) and local-time conversion/formatting for investigation windows |
| `src/lib/investigation-status.ts` | Investigation status vocabulary (Critical, Warning, Info, OK, Unknown) and `worstStatus` |
| `src/components/investigations/` | `InvestigationsPage` (`/investigations`, loaded on first visit): `NewInvestigationForm` (host, scope, window, end time; client and backend validation; uncertain outcomes point to the history), `InvestigationHistory`, `StatusCounts`; `StatusBadge` (icon plus visible label; `showDescription` adds the meaning as visible text) and `StatusLegend` (every status with its meaning) |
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
