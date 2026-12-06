import { formatAmount } from '../lib/format'

interface Row {
  label: string
  value: number
  extra?: number
}
/** Every chart has a table twin, so values are readable without hovering or seeing colour. */
export function DataTable({ rows, labelHeader, valueHeader, extraHeader }: { rows: Row[]; labelHeader: string; valueHeader: string; extraHeader?: string }) {
  return (
    <div className="max-h-72 overflow-auto">
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr className="text-left text-ink-2">
            <th className="sticky top-0 bg-surface py-1.5 pr-3 font-medium">{labelHeader}</th>
            <th className="sticky top-0 bg-surface py-1.5 pr-3 text-right font-medium">{valueHeader}</th>
            {extraHeader && <th className="sticky top-0 bg-surface py-1.5 text-right font-medium">{extraHeader}</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label} className="border-t border-grid">
              <td className="py-1.5 pr-3">{r.label}</td>
              <td className="py-1.5 pr-3 text-right tabular-nums">{formatAmount(r.value)}</td>
              {extraHeader && <td className="py-1.5 text-right tabular-nums">{r.extra === undefined ? '' : formatAmount(r.extra)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
