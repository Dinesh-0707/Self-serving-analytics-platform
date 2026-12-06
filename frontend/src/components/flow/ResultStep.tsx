import { useState } from 'react'
import { downloadResultFile } from '../../api/client'
import type { CleanResult, Dashboard as DashboardData, ResultFileName } from '../../api/types'
import { formatNumber } from '../../lib/format'
import { Dashboard } from '../Dashboard'
import { Button, Card } from '../ui/Card'
import { AskPanel } from './AskPanel'

const DOWNLOADS: { name: ResultFileName; label: string; hint: string }[] = [
  { name: 'clean.csv', label: 'Clean data', hint: 'The repaired file' },
  { name: 'rejected.csv', label: 'Set-aside rows', hint: 'Rows that could not be repaired' },
  { name: 'report.json', label: 'Cleaning report', hint: 'Every change, counted' },
  { name: 'columns.json', label: 'Column guide', hint: 'What each column means' },
]

export function ResultStep({ result, dashboard, dashboardError, onReset }: { result: CleanResult; dashboard: DashboardData | null; dashboardError?: string; onReset: () => void }) {
  const r = result.report
  const [failed, setFailed] = useState(false)
  const recovered = Object.values(r.values_recovered).reduce((a, n) => a + n, 0)
  return (
    <div className="space-y-4">
      <Card>
        <h2 className="text-base font-semibold">Your data is clean</h2>
        <p className="mt-1 max-w-prose text-[15px] text-ink-2">
          {formatNumber(r.rows_clean)} of {formatNumber(r.rows_in)} rows are ready. {formatNumber(recovered)} missing values were worked out exactly.
          {r.rows_rejected > 0 && ` ${formatNumber(r.rows_rejected)} rows were missing an amount that could not be rebuilt, so they were set aside instead of guessed.`}
          {r.duplicate_rows_removed > 0 && ` ${formatNumber(r.duplicate_rows_removed)} repeated rows were removed.`}
        </p>
        {r.warnings.map((w) => (
          <p key={w} className="mt-2 text-sm">
            {w}
          </p>
        ))}
        <ul className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {DOWNLOADS.map((d) => (
            <li key={d.name}>
              <button type="button" onClick={() => downloadResultFile(d.name).then(() => setFailed(false), () => setFailed(true))} className="block w-full rounded-lg border border-line p-3 text-left hover:bg-grid">
                <span className="block text-sm font-medium">{d.label}</span>
                <span className="block text-sm text-ink-2">{d.hint}</span>
              </button>
            </li>
          ))}
        </ul>
        {failed && (
          <p role="alert" className="mt-3 text-sm font-medium">
            That file could not be saved. Please try again.
          </p>
        )}
        <p className="mt-3 text-sm text-ink-2">Everything stays in this tab. Close it, or choose another file, and it is gone.</p>
      </Card>

      <AskPanel />

      {dashboard && <Dashboard data={dashboard} />}
      {!dashboard && !dashboardError && (
        <p role="status" className="text-sm text-ink-2">
          Building your dashboard...
        </p>
      )}
      {dashboardError && (
        <Card>
          <h2 className="text-base font-semibold">The cleaned file is ready, but a dashboard could not be built</h2>
          <p className="mt-1 text-[15px] text-ink-2">{dashboardError}</p>
        </Card>
      )}
      <Button onClick={onReset}>Clean another file</Button>
    </div>
  )
}
