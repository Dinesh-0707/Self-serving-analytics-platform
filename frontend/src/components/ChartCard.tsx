import { useState, type ReactNode } from 'react'
import { cn } from '../lib/cn'

/** A titled card with a Chart / Table switch. The table always carries the same numbers. */
export function ChartCard({ title, subtitle, chart, table, className }: { title: string; subtitle?: string; chart: ReactNode; table: ReactNode; className?: string }) {
  const [view, setView] = useState<'chart' | 'table'>('chart')
  return (
    <section className={cn('arrive rounded-xl border border-line bg-surface p-5', className)} aria-label={title}>
      <header className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">{title}</h2>
          {subtitle && <p className="mt-0.5 text-sm text-ink-2">{subtitle}</p>}
        </div>
        <div role="group" aria-label={`${title} view`} className="flex shrink-0 rounded-lg border border-line p-0.5 text-sm">
          {(['chart', 'table'] as const).map((v) => (
            <button
              key={v}
              type="button"
              aria-pressed={view === v}
              onClick={() => setView(v)}
              className={cn('rounded-md px-2.5 py-1 capitalize', view === v ? 'bg-grid font-medium text-ink' : 'text-ink-2 hover:text-ink')}
            >
              {v}
            </button>
          ))}
        </div>
      </header>
      {view === 'chart' ? chart : table}
    </section>
  )
}
