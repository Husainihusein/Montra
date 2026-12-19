import { Link } from "react-router"

interface PlaceholderPageProps {
  title: string
  description: string
}

/** Stands in for a page that a later Phase 3 step builds, so its route and link already work. */
export function PlaceholderPage({ title, description }: PlaceholderPageProps) {
  return (
    <main className="mx-auto flex max-w-[1600px] flex-col gap-2 px-4 py-8 sm:px-6">
      <h1 className="text-lg font-semibold tracking-tight">{title}</h1>
      <p className="max-w-prose text-sm text-muted-foreground">{description}</p>
    </main>
  )
}

/** Any path without a route. */
export function NotFoundPage() {
  return (
    <main className="mx-auto flex max-w-[1600px] flex-col gap-2 px-4 py-8 sm:px-6">
      <h1 className="text-lg font-semibold tracking-tight">Page not found</h1>
      <p className="text-sm text-muted-foreground">
        There is nothing at this address.{" "}
        <Link to="/" className="font-medium text-foreground underline underline-offset-4">
          Go to the dashboard
        </Link>
      </p>
    </main>
  )
}
