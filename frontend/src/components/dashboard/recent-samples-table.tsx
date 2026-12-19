import type { MetricSnapshot } from "@/api/types"
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { formatDateTime, formatPercent, formatThroughput } from "@/lib/format"

/**
 * The newest samples as a plain table: the chart data in a form screen readers and
 * number-minded readers can use directly. Newest first.
 */
export function RecentSamplesTable({ snapshots, rows = 10 }: { snapshots: MetricSnapshot[]; rows?: number }) {
  const recent = snapshots.slice(-rows).reverse()

  return (
    <Table className="text-xs tabular-nums">
      <TableCaption className="sr-only">The {recent.length} most recent samples, newest first</TableCaption>
      <TableHeader>
        <TableRow className="hover:bg-transparent">
          <TableHead className="h-8 pl-4 text-xs">Time</TableHead>
          <TableHead className="h-8 text-right text-xs">CPU</TableHead>
          <TableHead className="h-8 text-right text-xs">Memory</TableHead>
          <TableHead className="h-8 text-right text-xs">Disk</TableHead>
          <TableHead className="h-8 text-right text-xs">Download</TableHead>
          <TableHead className="h-8 pr-4 text-right text-xs">Upload</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {recent.map((snapshot) => (
          <TableRow key={snapshot.id}>
            <TableCell className="py-1.5 pl-4 text-muted-foreground">
              {formatDateTime(Date.parse(snapshot.timestamp))}
            </TableCell>
            <TableCell className="py-1.5 text-right">{formatPercent(snapshot.cpu.usage_percent)}</TableCell>
            <TableCell className="py-1.5 text-right">{formatPercent(snapshot.memory.usage_percent)}</TableCell>
            <TableCell className="py-1.5 text-right">{formatPercent(snapshot.disk.usage_percent)}</TableCell>
            <TableCell className="py-1.5 text-right">{formatThroughput(snapshot.network.download_mb_s)}</TableCell>
            <TableCell className="py-1.5 pr-4 text-right">{formatThroughput(snapshot.network.upload_mb_s)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
