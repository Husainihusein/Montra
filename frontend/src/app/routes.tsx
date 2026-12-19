import { Route, Routes, useParams } from "react-router"

import { AppShell } from "@/app/app-shell"
import { NotFoundPage, PlaceholderPage } from "@/app/placeholder-page"
import { Dashboard } from "@/components/dashboard/dashboard"

/** Every page of the app. The router itself (browser history, or memory in tests) is supplied
 * by the caller, so these routes can be rendered at any path. */
export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Dashboard />} />
        <Route path="investigations">
          <Route
            index
            element={
              <PlaceholderPage
                title="Investigations"
                description="Starting an investigation and browsing past ones will appear here."
              />
            }
          />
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
