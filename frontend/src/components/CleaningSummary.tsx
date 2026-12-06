import type { Dashboard } from '../api/types'
import { formatNumber } from '../lib/format'
import { Card } from './ui/Card'

/** What Stage 1 did to the raw file, in plain words. Shown on the demo so the pipeline is visible. */
export function CleaningSummary({ cleaning }: { cleaning: NonNullable<Dashboard['cleaning']> }) {
  const recovered = Object.entries(cleaning.values_recovered).reduce((a, [, n]) => a + n, 0)
  return (
    <Card className="arrive" aria-label="How the data was cleaned">
      <h2 className="text-base font-semibold">How this data was cleaned</h2>
      <p className="mt-2 max-w-prose text-[15px] leading-relaxed text-ink-2">
        The raw file had {formatNumber(cleaning.rows_in)} rows with missing and broken values. {formatNumber(recovered)} values were worked out exactly from other columns (for example, a price from the item name, or a quantity from the total). {formatNumber(cleaning.rows_rejected)} rows could not be
        repaired and were set aside, not guessed.
      </p>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-ink-2 hover:text-ink">See each repair</summary>
        <ul className="mt-2 space-y-1">
          {Object.entries(cleaning.values_recovered).map(([what, n]) => (
            <li key={what} className="flex justify-between gap-4 border-t border-grid py-1">
              <span>{what}</span>
              <span className="tabular-nums">{formatNumber(n)}</span>
            </li>
          ))}
        </ul>
      </details>
    </Card>
  )
}
