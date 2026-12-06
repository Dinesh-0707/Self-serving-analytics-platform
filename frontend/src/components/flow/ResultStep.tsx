import { fileUrl } from '../../api/client'
import type { CleanResult, Dashboard as DashboardData } from '../../api/types'
import { formatNumber } from '../../lib/format'
import { Dashboard } from '../Dashboard'
import { Button, Card } from '../ui/Card'
import { AskPanel } from './AskPanel'

const DOWNLOADS: { name: keyof CleanResult['files']; label: string; hint: string }[] = [
  { name: 'clean.csv', label: 'Clean data', hint: 'The repaired file' },
  { name: 'rejected.csv', label: 'Set-aside rows', hint: 'Rows that could not be repaired' },
  { name: 'report.json', label: 'Cleaning report', hint: 'Every change, counted' },
  { name: 'columns.json', label: 'Column guide', hint: 'What each column means' },
]

export function ResultStep({ result, dashboard, dashboardError, onReset }: { result: CleanResult; dashboard: DashboardData | null; dashboardError?: string; onReset: () => void }) {
  const r = result.report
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
              <a href={fileUrl(result.files[d.name])} download={d.name} className="block rounded-lg border border-line p-3 hover:bg-grid">
                <span className="block text-sm font-medium">{d.label}</span>
                <span className="block text-sm text-ink-2">{d.hint}</span>
              </a>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-sm text-ink-2">These downloads are deleted after {Math.round(result.expires_in_seconds / 60)} minutes.</p>
      </Card>

      <AskPanel sessionId={result.session_id} />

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
