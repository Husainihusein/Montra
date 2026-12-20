import { BookOpen } from "lucide-react"
import type { ReactNode } from "react"
import { Link } from "react-router"

import { isNotFound } from "@/api/client"
import type { FindingGuidance, GuidedStages } from "@/api/types"
import { ChartError } from "@/components/investigations/charts/chart-states"
import { Skeleton } from "@/components/ui/skeleton"
import { useFindingGuidance } from "@/hooks/use-guidance"

import { Prose } from "./prose"

export type GuidedFinding = FindingGuidance & { guidance: GuidedStages }

interface GuidanceLoaderProps {
  investigationId: number
  /** The finding's database id (Finding.id), not its rule id. */
  findingId: number
  /** Rendered once guidance has loaded and exists for this finding. */
  children: (guidance: GuidedFinding) => ReactNode
}

/**
 * Loads a finding's guidance and handles every state other than success: loading, errors (a 404
 * is final; other errors can be retried) and findings for which no guidance exists, which show
 * the lesson's text for their status instead.
 */
export function GuidanceLoader({ investigationId, findingId, children }: GuidanceLoaderProps) {
  const query = useFindingGuidance(investigationId, findingId)

  if (query.isPending) return <GuidanceSkeleton />
  if (query.isError) {
    return isNotFound(query.error) ? (
      <ChartError message="Guidance for this finding could not be found." />
    ) : (
      <ChartError message="Couldn't load the guidance for this finding." onRetry={() => void query.refetch()} />
    )
  }
  const data = query.data
  if (data.guidance === null) return <GuidanceUnavailable guidance={data} />
  return <>{children({ ...data, guidance: data.guidance })}</>
}

export function GuidanceSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading the guidance" className="flex flex-col gap-2">
      <Skeleton className="h-4 w-56 max-w-full" />
      <Skeleton className="h-16 w-full" />
      <Skeleton className="h-4 w-40 max-w-full" />
    </div>
  )
}

/** No guided steps exist for this finding (e.g. its rule has none yet): fall back to the lesson. */
export function GuidanceUnavailable({ guidance }: { guidance: FindingGuidance }) {
  const { lesson, lesson_guidance: lessonText } = guidance
  return (
    <div className="flex flex-col gap-2 text-sm">
      <p className="text-muted-foreground">Step-by-step guidance isn't available for this finding yet.</p>
      {lesson && lessonText && (
        <blockquote className="border-l-2 pl-3">
          <p className="text-xs text-muted-foreground">From the lesson “{lesson.title}”:</p>
          <p>
            <Prose text={lessonText} />
          </p>
        </blockquote>
      )}
      {lesson && (
        <p className="text-xs">
          <Link to={`/learn/${lesson.key}`} className="inline-flex items-center gap-1.5 font-medium underline underline-offset-4">
            <BookOpen aria-hidden className="size-3.5" />
            Read the lesson: {lesson.title}
          </Link>
        </p>
      )}
    </div>
  )
}
