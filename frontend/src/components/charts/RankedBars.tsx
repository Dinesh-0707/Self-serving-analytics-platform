import type { ChartPoint } from '../../api/types'
import { formatAmount, percent } from '../../lib/format'

/**
 * Ranked horizontal bars. Used for items and for every "share of the whole" breakdown
 * (instead of a donut, because lengths are easier to compare than angles).
 * Bars are one hue, thin, with a rounded data end. The value sits at the end of each bar.
 */
export function RankedBars({ data, whole, label }: { data: ChartPoint[]; whole?: number; label: string }) {
  const max = Math.max(...data.map((d) => d.value), 1)
  const sum = whole ?? data.reduce((a, d) => a + d.value, 0)
  return (
    <ol className="space-y-3" aria-label={label}>
      {data.map((d) => (
        <li key={d.label} className="grid grid-cols-[minmax(0,9rem)_1fr] items-center gap-x-3 sm:grid-cols-[minmax(0,11rem)_1fr]">
          <span className="truncate text-sm" title={d.label}>
            {d.label}
          </span>
          <div className="flex items-center gap-2">
            <div className="h-5 flex-1">
              <div
                className="h-full rounded-r-[4px] bg-series"
                style={{ width: `${Math.max((d.value / max) * 100, 0.5)}%` }}
                role="img"
                aria-label={`${d.label}: ${formatAmount(d.value)}, ${percent(d.value, sum).toFixed(1)} percent`}
              />
            </div>
            <span className="w-20 shrink-0 text-right text-sm tabular-nums text-ink">{formatAmount(d.value)}</span>
          </div>
        </li>
      ))}
    </ol>
  )
}
