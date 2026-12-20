import { getJson } from "@/api/client"
import type { Lesson, LessonSummary } from "@/api/types"

const BASE = "/api/v1/lessons"

/** GET /api/v1/lessons: the latest version of every lesson, in learning order. */
export function listLessons(signal?: AbortSignal) {
  return getJson<LessonSummary[]>(BASE, signal)
}

/** GET /api/v1/lessons/{key}: the latest version of one lesson. A 404 means there is no such lesson. */
export function getLesson(key: string, signal?: AbortSignal) {
  return getJson<Lesson>(`${BASE}/${encodeURIComponent(key)}`, signal)
}
