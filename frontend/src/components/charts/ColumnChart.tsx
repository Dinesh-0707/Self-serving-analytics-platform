import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { ChartPoint } from '../../api/types'
import { formatCompact, formatNumber } from '../../lib/format'

export function ColumnChart({ data, measure }: { data: ChartPoint[]; measure: string }) {
  return (
    <div className="h-64 w-full" role="img" aria-label={`${measure} by category, ${data.length} bars`}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--grid)" vertical={false} />
          <XAxis dataKey="label" tickFormatter={(l: string) => l.slice(0, 3)} tick={{ fill: 'var(--ink-2)', fontSize: 12 }} axisLine={{ stroke: 'var(--baseline)' }} tickLine={false} />
          <YAxis tickFormatter={formatCompact} tick={{ fill: 'var(--ink-2)', fontSize: 12 }} axisLine={false} tickLine={false} width={44} domain={[0, 'auto']} />
          <Tooltip
            cursor={{ fill: 'var(--grid)', opacity: 0.5 }}
            contentStyle={{ background: 'var(--surface)', border: '1px solid var(--grid)', borderRadius: 8, color: 'var(--ink)' }}
            labelStyle={{ color: 'var(--ink-2)' }}
            itemStyle={{ color: 'var(--ink)' }}
            formatter={(v) => [formatNumber(Number(v)), measure]}
          />
          <Bar dataKey="value" fill="var(--series-1)" maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
