import type { Chart, Dashboard as DashboardData } from '../api/types'
import { formatPeriod } from '../lib/format'
import { ChartCard } from './ChartCard'
import { ColumnChart } from './charts/ColumnChart'
import { RankedBars } from './charts/RankedBars'
import { TrendChart } from './charts/TrendChart'
import { CleaningSummary } from './CleaningSummary'
import { DataTable } from './DataTable'
import { Insights } from './Insights'
import { KpiRow } from './KpiRow'

function ChartView({ chart, measure }: { chart: Chart; measure: string }) {
  const isPeriod = chart.id === 'trend'
  const rows = chart.data.map((d) => ({ label: isPeriod ? formatPeriod(d.label) : d.label, value: d.value, extra: d.units }))
  const hasUnits = chart.data.some((d) => d.units !== undefined)
  const shown = chart.data.length
  const subtitle = chart.total_items && chart.total_items > shown ? `Top ${shown} of ${chart.total_items}` : undefined

  let body
  if (chart.type === 'line') body = <TrendChart data={chart.data} measure={measure} />
  else if (chart.type === 'bar') body = <ColumnChart data={chart.data} measure={measure} />
  // bar_horizontal and donut are both drawn as ranked bars
  else body = <RankedBars data={chart.data} whole={chart.total} label={chart.title} />

  return (
    <ChartCard
      title={chart.title}
      subtitle={subtitle}
      chart={body}
      table={<DataTable rows={rows} labelHeader={chart.column ?? (isPeriod ? 'Period' : 'Name')} valueHeader={measure} extraHeader={hasUnits ? 'Units' : undefined} />}
      className={chart.type === 'line' ? 'lg:col-span-2' : undefined}
    />
  )
}

export function Dashboard({ data }: { data: DashboardData }) {
  return (
    <div className="space-y-4">
      <KpiRow kpis={data.kpis} measure={data.measure} />
      <Insights insights={data.insights} notes={data.notes} />
      <div className="grid gap-4 lg:grid-cols-2">
        {data.charts.map((c) => (
          <ChartView key={c.id} chart={c} measure={data.measure} />
        ))}
      </div>
      {data.skipped.length > 0 && (
        <p className="text-sm text-ink-2">
          Not shown: {data.skipped.map((s) => `${s.what} (${s.reason})`).join('; ')}.
        </p>
      )}
      {data.cleaning && <CleaningSummary cleaning={data.cleaning} />}
    </div>
  )
}
