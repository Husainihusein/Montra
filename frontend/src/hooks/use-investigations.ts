import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { createInvestigation, getInvestigation, listInvestigations } from "@/api/investigations"
import type { InvestigationRequest, InvestigationResponse } from "@/api/types"

export const INVESTIGATION_LIST_LIMIT = 20

export const investigationKeys = {
  all: ["investigations"] as const,
  lists: () => [...investigationKeys.all, "list"] as const,
  list: (hostname: string | undefined, limit: number) => [...investigationKeys.lists(), { hostname, limit }] as const,
  detail: (id: number) => [...investigationKeys.all, "detail", id] as const,
}

/** Recent investigations, newest first. Not polled: new ones appear when this app creates them. */
export function useInvestigations(hostname?: string, limit: number = INVESTIGATION_LIST_LIMIT) {
  return useQuery({
    queryKey: investigationKeys.list(hostname, limit),
    queryFn: ({ signal }) => listInvestigations({ hostname, limit }, signal),
  })
}

/** One investigation. A completed investigation never changes, so it is never refetched. */
export function useInvestigation(id: number | undefined) {
  return useQuery({
    queryKey: investigationKeys.detail(id ?? -1),
    queryFn: ({ signal }) => getInvestigation(id!, signal),
    enabled: id !== undefined && Number.isInteger(id) && id > 0,
    staleTime: Infinity,
  })
}

/**
 * Run an investigation. Never retried: each POST stores a new investigation, and most failures
 * leave the outcome unknown (only a 404 or 422 guarantees nothing was stored; see
 * creationDefinitelyFailed and creationMayHaveSucceeded).
 */
export function useCreateInvestigation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: InvestigationRequest) => createInvestigation(request),
    retry: false,
    onSuccess: (investigation: InvestigationResponse) => {
      queryClient.setQueryData(investigationKeys.detail(investigation.id), investigation)
      void queryClient.invalidateQueries({ queryKey: investigationKeys.lists() })
    },
    // The request may have created one even though it failed: refresh the history.
    onError: () => void queryClient.invalidateQueries({ queryKey: investigationKeys.lists() }),
  })
}
