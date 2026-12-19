import { lazy, Suspense, type ReactNode } from "react"
import { Route, Routes, useParams } from "react-router"

import { AppShell } from "@/app/app-shell"
import { NotFoundPage, PlaceholderPage } from "@/app/placeholder-page"
import { Dashboard } from "@/components/dashboard/dashboard"
import { Skeleton } from "@/components/ui/skeleton"

// Loaded on first visit, so the dashboard's bundle does not grow with the investigation pages.
const InvestigationsPage = lazy(() =>
  import("@/components/investigations/investigations-page").then((module) => ({ default: module.InvestigationsPage })),
)

/** Every page of the app. The router itself (browser history, or memory in tests) is supplied
 * by the caller, so these routes can be rendered at any path. */
export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Dashboard />} />
        <Route path="investigations">
          <Route index element={<Lazy><InvestigationsPage /></Lazy>} />
          <Route path=":id" element={<InvestigationPlaceholder />} />
        </Route>
        <Route path="learn">
          <Route
            index
            element={
              <PlaceholderPage title="Learn" description="The lesson library will appear here." />
            }
          />
          <Route path=":key" element={<LessonPlaceholder />} />
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}

function InvestigationPlaceholder() {
  const { id } = useParams()
  return <PlaceholderPage title={`Investigation ${id}`} description="Investigation results will appear here." />
}

function LessonPlaceholder() {
  const { key } = useParams()
  return <PlaceholderPage title={`Lesson: ${key}`} description="This lesson will appear here." />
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
