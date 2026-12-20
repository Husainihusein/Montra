import { Fragment } from "react"

/**
 * Lesson and guidance text. The only markup is `backticks` for inline code; everything else is
 * plain text. Rendered as React elements, never as HTML, so content cannot inject markup.
 */
export function Prose({ text }: { text: string }) {
  const pieces = text.split("`")
  // An unmatched backtick leaves an odd piece count: show the text as it is.
  if (pieces.length % 2 === 0) return <>{text}</>
  return (
    <>
      {pieces.map((piece, index) =>
        index % 2 === 1 ? (
          <code key={index} className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]">
            {piece}
          </code>
        ) : (
          <Fragment key={index}>{piece}</Fragment>
        ),
      )}
    </>
  )
}
