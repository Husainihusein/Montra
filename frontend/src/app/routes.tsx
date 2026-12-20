import { lazy, Suspense, type ReactNode } from "react"
import { Route, Routes } from "react-router"

import { AppShell } from "@/app/app-shell"
import { NotFoundPage, PlaceholderPage } from "@/app/placeholder-page"
import { Dashboard } from "@/components/dashboard/dashboard"
import { Skeleton } from "@/components/ui/skeleton"

// Loaded on first visit, so the dashboard's bundle does not grow with the investigation pages.
const InvestigationsPage = lazy(() =>
  import("@/components/investigations/investigations-page").then((module) => ({ default: module.InvestigationsPage })),
)
const InvestigationPage = lazy(() =>
  import("@/components/investigations/investigation-page").then((module) => ({ default: module.InvestigationPage })),
)
const LessonPage = lazy(() => import("@/components/learn/lesson-page").then((module) => ({ default: module.LessonPage })))

/** Every page of the app. The router itself (browser history, or memory in tests) is supplied
 * by the caller, so these routes can be rendered at any path. */
export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Dashboard />} />
        <Route path="investigations">
          <Route index element={<Lazy><InvestigationsPage /></Lazy>} />
          <Route path=":id" element={<Lazy><InvestigationPage /></Lazy>} />
        </Route>
        <Route path="learn">
          <Route
            index
            element={
              <PlaceholderPage title="Learn" description="The lesson library will appear here." />
            }
          />
          <Route path=":key" element={<Lazy><LessonPage /></Lazy>} />
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}

function Lazy({ children }: { children: ReactNode }) {
  return (
    <Suspense
      fallback={
        <main aria-busy="true" aria-label="Loading page" className="mx-auto flex max-w-[1600px] flex-col gap-3 px-4 py-4 sm:px-6">
          <Skeleton className="h-6 w-48" />
          <Skeleton className="h-64 rounded-lg" />
        </main>
      }
    >
      {children}
    </Suspense>
  )
}
