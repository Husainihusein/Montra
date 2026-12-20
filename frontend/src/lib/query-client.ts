import { QueryClient } from "@tanstack/react-query"

import { ApiError, isNotFound } from "@/api/client"

/** Retry network hiccups twice, but never retry a 404 ("no data yet" is a real answer). */
export function retryUnlessNotFound(failureCount: number, error: unknown): boolean {
  return !isNotFound(error) && failureCount < 2
}

/**
 * For requests whose 4xx answers are final (a 422 for a bad window can't succeed on retry):
 * retry only network failures and server errors, twice.
 */
export function retryUnlessClientError(failureCount: number, error: unknown): boolean {
  return !isClientError(error) && failureCount < 2
}

/** A 4xx answer: the request itself was refused, so sending it again gives the same answer. */
export function isClientError(error: unknown): boolean {
  return error instanceof ApiError && error.status >= 400 && error.status < 500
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
