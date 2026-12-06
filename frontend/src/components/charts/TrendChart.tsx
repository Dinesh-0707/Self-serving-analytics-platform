import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { ChartPoint } from '../../api/types'
import { formatCompact, formatNumber, formatPeriod, formatPeriodShort } from '../../lib/format'

/** One line, one axis. Solid hairline grid, ink-coloured text, tooltip that only repeats what the table holds. */
export function TrendChart({ data, measure }: { data: ChartPoint[]; measure: string }) {
  return (
    <div className="h-64 w-full" role="img" aria-label={`${measure} over time, ${data.length} points`}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--grid)" vertical={false} />
          <XAxis dataKey="label" tickFormatter={formatPeriodShort} tick={{ fill: 'var(--ink-2)', fontSize: 12 }} axisLine={{ stroke: 'var(--baseline)' }} tickLine={false} minTickGap={16} />
          <YAxis tickFormatter={formatCompact} tick={{ fill: 'var(--ink-2)', fontSize: 12 }} axisLine={false} tickLine={false} width={44} domain={[0, 'auto']} />
          <Tooltip
            cursor={{ stroke: 'var(--baseline)' }}
            contentStyle={{ background: 'var(--surface)', border: '1px solid var(--grid)', borderRadius: 8, color: 'var(--ink)' }}
            labelStyle={{ color: 'var(--ink-2)' }}
            itemStyle={{ color: 'var(--ink)' }}
            labelFormatter={(l) => formatPeriod(String(l))}
            formatter={(v) => [formatNumber(Number(v)), measure]}
          />
          <Line type="monotone" dataKey="value" stroke="var(--series-1)" strokeWidth={2} dot={{ r: 4, fill: 'var(--series-1)', stroke: 'var(--surface)', strokeWidth: 2 }} activeDot={{ r: 5 }} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
