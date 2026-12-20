import { BookOpen, CircleAlert, SearchX, Unplug } from "lucide-react"
import type { ReactNode } from "react"
import { Link, useParams } from "react-router"

import { isNotFound } from "@/api/client"
import { isUnreachable } from "@/api/investigations"
import type { Lesson, LessonSummary } from "@/api/types"
import { CommandCard } from "@/components/guidance/command-card"
import { Prose } from "@/components/guidance/prose"
import { StatusBadge } from "@/components/investigations/status-badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { isLessonKey, useLesson, useLessons } from "@/hooks/use-lessons"
import { INVESTIGATION_STATUSES } from "@/lib/investigation-status"
import { ENVIRONMENT_LABELS } from "@/lib/guidance"
import { LESSON_CATEGORY_LABELS } from "@/lib/lessons"

/** /learn/:key — one lesson, rendered from the backend's lesson content as it is. */
export function LessonPage() {
  const { key } = useParams()
  const query = useLesson(key)

  if (!isLessonKey(key) || isNotFound(query.error)) {
    return (
      <Frame>
        <Notice icon={<SearchX className="size-6" />} title="Lesson not found" role="status">
          <p>There is no lesson at this address.</p>
        </Notice>
      </Frame>
    )
  }
  if (query.isPending) {
    return (
      <Frame>
        <div aria-busy="true" aria-label="Loading the lesson" className="flex flex-col gap-3">
          <Skeleton className="h-24 rounded-lg" />
          <Skeleton className="h-48 rounded-lg" />
          <Skeleton className="h-64 rounded-lg" />
        </div>
      </Frame>
    )
  }
  if (query.isError) {
    const unreachable = isUnreachable(query.error)
    return (
      <Frame>
        <Notice
          icon={unreachable ? <Unplug className="size-6" /> : <CircleAlert className="size-6" />}
          title={unreachable ? "Backend unreachable" : "Couldn't load the lesson"}
          role="alert"
        >
          <p>{unreachable ? "Montra can't reach its backend. Check that it is running on port 8000." : query.error instanceof Error ? query.error.message : "Something went wrong."}</p>
          <Button variant="outline" size="xs" className="mt-3" onClick={() => void query.refetch()} disabled={query.isFetching}>
            {query.isFetching ? "Retrying…" : "Try again"}
          </Button>
        </Notice>
      </Frame>
    )
  }
  return (
    <Frame>
      <LessonView lesson={query.data} />
    </Frame>
  )
}

function LessonView({ lesson }: { lesson: Lesson }) {
  const statuses = INVESTIGATION_STATUSES.filter((status) => lesson.status_guidance[status])

  return (
    <article aria-labelledby="lesson-title" className="flex flex-col gap-3">
      <header className="flex flex-col gap-1 rounded-lg border bg-panel p-4">
        <p className="text-xs text-muted-foreground">
          {LESSON_CATEGORY_LABELS[lesson.category]} · Lesson v{lesson.version}
        </p>
        <h1 id="lesson-title" className="text-lg font-semibold tracking-tight">
          {lesson.title}
        </h1>
        <p className="max-w-prose text-sm text-muted-foreground">
          <Prose text={lesson.summary} />
        </p>
      </header>

      <Section title="The idea">
        <Paragraphs items={lesson.concept} />
      </Section>
      <Section title="Why it matters">
        <Paragraphs items={lesson.why_it_matters} />
      </Section>
      <Section title="How Montra measures it">
        <Paragraphs items={lesson.how_montra_measures} />
      </Section>

      {statuses.length > 0 && (
        <Section title="What each result means" caption="How to read a finding about this, for each status it can have.">
          <dl className="flex flex-col gap-3">
            {statuses.map((status) => (
              <div key={status} className="flex flex-col gap-1">
                <dt>
                  <StatusBadge status={status} />
                </dt>
                <dd className="max-w-prose text-sm">
                  <Prose text={lesson.status_guidance[status]!} />
                </dd>
              </div>
            ))}
          </dl>
        </Section>
      )}

      {lesson.commands.length > 0 && (
        <Section
          title="Check it yourself"
          caption="Read-only Linux commands you can run on the machine. Montra never runs them for you."
        >
          <div className="flex flex-col gap-3">
            {lesson.commands.map((command) => (
              <CommandCard key={command.id} resolved={{ lesson: lesson.key, command, values: {} }} />
            ))}
          </div>
        </Section>
      )}

      {lesson.terms.length > 0 && (
        <Section title="Terms">
          <dl className="flex max-w-prose flex-col gap-2 text-sm">
            {lesson.terms.map((term) => (
              <div key={term.term}>
                <dt className="font-medium">{term.term}</dt>
                <dd className="text-muted-foreground">
                  <Prose text={term.definition} />
                </dd>
              </div>
            ))}
          </dl>
        </Section>
      )}

      {lesson.environment_notes.length > 0 && (
        <Section title="On other systems" caption="Where this works differently from a typical Linux machine.">
          <ul className="flex max-w-prose flex-col gap-2 text-sm">
            {lesson.environment_notes.map((note) => (
              <li key={note.environment + note.note}>
                <span className="font-medium">{ENVIRONMENT_LABELS[note.environment]}:</span> <Prose text={note.note} />
              </li>
            ))}
          </ul>
        </Section>
      )}

      {lesson.related.length > 0 && <RelatedLessons keys={lesson.related} />}
    </article>
  )
}

/** Links to related lessons, titled from the lesson list (the key alone if the list is unavailable). */
function RelatedLessons({ keys }: { keys: string[] }) {
  const { data } = useLessons()
  const byKey = new Map<string, LessonSummary>((data ?? []).map((lesson) => [lesson.key, lesson]))

  return (
    <Section title="Related lessons">
      <ul className="flex flex-col gap-2 text-sm">
        {keys.map((key) => {
          const related = byKey.get(key)
          return (
            <li key={key}>
              <Link to={`/learn/${key}`} className="inline-flex items-center gap-1.5 font-medium underline underline-offset-4">
                <BookOpen aria-hidden className="size-3.5 shrink-0" />
                {related?.title ?? key}
              </Link>
              {related && (
                <p className="text-xs text-muted-foreground">
                  <Prose text={related.summary} />
                </p>
              )}
            </li>
          )
        })}
      </ul>
    </Section>
  )
}

function Section({ title, caption, children }: { title: string; caption?: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-2 rounded-lg border bg-panel p-4">
      <div>
        <h2 className="text-sm font-medium">{title}</h2>
        {caption && <p className="text-xs text-muted-foreground">{caption}</p>}
      </div>
      {children}
    </section>
  )
}

function Paragraphs({ items }: { items: string[] }) {
  return (
    <div className="flex max-w-prose flex-col gap-2 text-sm">
      {items.map((item) => (
        <p key={item}>
          <Prose text={item} />
        </p>
      ))}
    </div>
  )
}

function Frame({ children }: { children: ReactNode }) {
  return <main className="mx-auto flex w-full max-w-4xl flex-col gap-3 px-4 py-4 sm:px-6">{children}</main>
}

function Notice({ icon, title, role, children }: { icon: ReactNode; title: string; role: "status" | "alert"; children: ReactNode }) {
  return (
    <div role={role} className="flex flex-col items-center gap-3 rounded-lg border bg-panel px-6 py-16 text-center">
      <div aria-hidden className="text-muted-foreground">{icon}</div>
      <h1 className="text-sm font-medium">{title}</h1>
      <div className="flex max-w-md flex-col items-center text-sm text-muted-foreground">{children}</div>
    </div>
  )
}
