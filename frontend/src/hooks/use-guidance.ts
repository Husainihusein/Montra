import { useQuery } from "@tanstack/react-query"

import { isNotFound } from "@/api/client"
import { getFindingGuidance } from "@/api/guidance"
import type { FindingGuidance, GuidedStages } from "@/api/types"
import { investigationKeys } from "@/hooks/use-investigations"
import { retryUnlessClientError } from "@/lib/query-client"

export const guidanceKeys = {
  finding: (investigationId: number, findingId: number) =>
    [...investigationKeys.detail(investigationId), "findings", findingId, "guidance"] as const,
}

const validId = (id: number | undefined): id is number => id !== undefined && Number.isInteger(id) && id > 0

/**
 * A finding's guidance. It is chosen from the stored finding alone, so it does not change while
 * the page is open: fetched once per finding and kept. A 404 is final and not retried.
 */
export function useFindingGuidance(investigationId: number | undefined, findingId: number | undefined) {
  return useQuery({
    queryKey: guidanceKeys.finding(investigationId ?? -1, findingId ?? -1),
    queryFn: ({ signal }) => getFindingGuidance(investigationId!, findingId!, signal),
    enabled: validId(investigationId) && validId(findingId),
    staleTime: Infinity,
    retry: retryUnlessClientError,
  })
}

export type GuidedFinding = FindingGuidance & { guidance: GuidedStages }

/** A finding's guidance as the page shows it: one of four states, never a raw query. */
export type GuidanceState =
  | { kind: "loading" }
  | { kind: "error"; notFound: boolean; retry: () => void; retrying: boolean }
  /** No guidance exists for this finding's rule version: the lesson's text is shown instead. */
  | { kind: "fallback"; guidance: FindingGuidance }
  | { kind: "guided"; guidance: GuidedFinding }

export function useGuidanceState(investigationId: number | undefined, findingId: number | undefined): GuidanceState {
  const query = useFindingGuidance(investigationId, findingId)
  if (query.isPending) return { kind: "loading" }
  if (query.isError) {
    return { kind: "error", notFound: isNotFound(query.error), retry: () => void query.refetch(), retrying: query.isFetching }
  }
  const data = query.data
  return data.guidance === null ? { kind: "fallback", guidance: data } : { kind: "guided", guidance: { ...data, guidance: data.guidance } }
}
