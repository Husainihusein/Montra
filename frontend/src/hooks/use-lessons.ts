import { useQuery } from "@tanstack/react-query"

import { getLesson, listLessons } from "@/api/lessons"
import { retryUnlessClientError } from "@/lib/query-client"

export const lessonKeys = {
  all: ["lessons"] as const,
  list: () => [...lessonKeys.all, "list"] as const,
  detail: (key: string) => [...lessonKeys.all, "detail", key] as const,
}

/** Lesson keys as the backend defines them (lowercase letters, digits and hyphens, at most 64). */
export function isLessonKey(key: string | undefined): key is string {
  return key !== undefined && /^[a-z0-9-]{1,64}$/.test(key)
}

// Lessons are part of the backend's code: they only change when it is redeployed, so they are
// fetched once per page load. A 404 (no such lesson) is final.

/** Every lesson's summary, in learning order. */
export function useLessons() {
  return useQuery({
    queryKey: lessonKeys.list(),
    queryFn: ({ signal }) => listLessons(signal),
    staleTime: Infinity,
    retry: retryUnlessClientError,
  })
}

/** One lesson. A key that cannot be a lesson's is not requested. */
export function useLesson(key: string | undefined) {
  return useQuery({
    queryKey: lessonKeys.detail(key ?? ""),
    queryFn: ({ signal }) => getLesson(key!, signal),
    enabled: isLessonKey(key),
    staleTime: Infinity,
    retry: retryUnlessClientError,
  })
}
