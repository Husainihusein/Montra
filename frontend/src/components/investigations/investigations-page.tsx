import { Panel } from "@/components/dashboard/panel"
import { InvestigationHistory } from "@/components/investigations/investigation-history"
import { NewInvestigationForm } from "@/components/investigations/new-investigation-form"
import { StatusLegend } from "@/components/investigations/status-badge"
import { useDefaultHost } from "@/hooks/use-metrics"

/** /investigations: start an investigation and browse past ones. */
export function InvestigationsPage() {
  // Shares the dashboard's cached "latest snapshot" query; stops polling once a host is known.
  const defaultHost = useDefaultHost(5000)

  return (
    <main className="mx-auto flex max-w-[1600px] flex-col gap-3 px-4 py-4 sm:px-6">
      <header className="flex flex-col gap-1">
        <h1 className="text-lg font-semibold tracking-tight">Investigations</h1>
        <p className="max-w-prose text-sm text-muted-foreground">
          An investigation checks a window of stored metrics against Montra's rules and explains each
          finding: what was measured, how the conclusion was reached, and how to check it yourself.
        </p>
      </header>

      <div className="grid items-start gap-3 lg:grid-cols-[minmax(320px,420px)_1fr]">
        <Panel title="New investigation" className="pb-1">
          <NewInvestigationForm defaultHost={defaultHost.data} />
        </Panel>
        <div className="flex min-w-0 flex-col gap-3">
          <Panel title="History">
            <InvestigationHistory />
          </Panel>
          <Panel title="What the statuses mean">
            <StatusLegend className="px-2 pt-1" />
          </Panel>
        </div>
      </div>
    </main>
  )
}
