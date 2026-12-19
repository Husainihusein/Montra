import { QueryClient } from "@tanstack/react-query"

import { isNotFound } from "@/api/client"

/** Retry network hiccups twice, but never retry a 404 ("no data yet" is a real answer). */
export function retryUnlessNotFound(failureCount: number, error: unknown): boolean {
  return !isNotFound(error) && failureCount < 2
}

/** The app's QueryClient. Tests create their own with retries off. */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: retryUnlessNotFound,
        // Metrics change constantly; polling (per query) decides freshness, not focus events.
        refetchOnWindowFocus: false,
      },
    },
  })
}
