import type { Kpi } from '../api/types'
import { formatKpi } from '../lib/format'

/** One hero number (the total), then the supporting figures as plain tiles. */
export function KpiRow({ kpis, measure }: { kpis: Kpi[]; measure: string }) {
  const hero = kpis.find((k) => k.id === 'total') ?? kpis[0]
  const rest = kpis.filter((k) => k !== hero)
  if (!hero) return null
  return (
    <div className="arrive grid gap-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,2fr)]">
      <section className="rounded-xl border border-line bg-surface p-6" aria-label={hero.label}>
        <p className="text-sm text-ink-2">{hero.label}</p>
        <p className="mt-1 text-6xl font-bold leading-none tracking-tight tabular-nums" data-testid="hero">
          {formatKpi(hero.value, hero.format)}
        </p>
        <p className="mt-3 text-sm text-ink-2">{measure === 'Revenue' ? 'All sales in the cleaned file' : 'Rows counted, because no amount column was found'}</p>
      </section>
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4 lg:grid-cols-2">
        {rest.map((k) => (
          <div key={k.id} className="rounded-xl border border-line bg-surface p-4">
            <dt className="text-sm text-ink-2">{k.label}</dt>
            <dd className="mt-1 text-2xl font-semibold tabular-nums">{typeof k.value === 'string' ? <span className="text-lg">{formatKpi(k.value, k.format)}</span> : formatKpi(k.value, k.format)}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}
