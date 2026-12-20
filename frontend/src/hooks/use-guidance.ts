import { useQuery } from "@tanstack/react-query"

import { getFindingGuidance } from "@/api/guidance"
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
