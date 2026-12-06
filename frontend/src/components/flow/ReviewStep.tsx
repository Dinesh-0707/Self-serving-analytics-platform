import { ROLES, type Profile, type ProfileColumn } from '../../api/types'
import { formatNumber } from '../../lib/format'
import { Button, Card } from '../ui/Card'

const ROLE_LABEL: Record<string, string> = {
  date: 'Date',
  total: 'Total amount',
  'unit price': 'Price per unit',
  quantity: 'Quantity',
  item: 'Item',
  payment: 'Payment method',
  location: 'Location',
  customer: 'Customer',
  id: 'ID',
  other: 'Not used',
}

function Confidence({ column }: { column: ProfileColumn }) {
  if (column.role === 'other') return <span className="text-ink-2">No match found</span>
  return <span className="text-ink-2">{column.role_confidence === 'high' ? 'Confident' : column.role_confidence === 'medium' ? 'Fairly sure' : 'Unsure, please check'}</span>
}

export function ReviewStep(props: {
  profile: Profile
  overrides: Record<string, string>
  confirmed: string[]
  refreshing: boolean
  error?: string
  fileName: string
  onRole: (column: string, role: string) => void
  onToggle: (id: string) => void
  onClean: () => void
  onBack: () => void
}) {
  const { profile, confirmed, refreshing, error } = props
  return (
    <div className="space-y-4">
      <Card>
        <h2 className="text-base font-semibold">Check what we found in {props.fileName}</h2>
        <p className="mt-1 max-w-prose text-[15px] text-ink-2">
          {formatNumber(profile.rows)} rows, {formatNumber(profile.summary.empty_cells)} empty cells and {formatNumber(profile.summary.placeholder_cells)} placeholder values such as ERROR or UNKNOWN. Tell us what each column means; we guessed from the names and values.
        </p>
        {profile.warnings.map((w) => (
          <p key={w} className="mt-2 text-sm">
            {w}
          </p>
        ))}
        <div className={refreshing ? 'mt-4 overflow-x-auto opacity-60' : 'mt-4 overflow-x-auto'} aria-busy={refreshing}>
          <table className="w-full min-w-[34rem] border-collapse text-sm">
            <thead>
              <tr className="text-left text-ink-2">
                <th className="py-1.5 pr-3 font-medium">Column</th>
                <th className="py-1.5 pr-3 font-medium">Examples</th>
                <th className="py-1.5 pr-3 font-medium">Missing</th>
                <th className="py-1.5 pr-3 font-medium">This column is</th>
                <th className="py-1.5 font-medium">Our guess</th>
              </tr>
            </thead>
            <tbody>
              {profile.columns.map((c) => {
                const missing = c.empty + Object.values(c.placeholders).reduce((a, n) => a + n, 0)
                return (
                  <tr key={c.name} className="border-t border-grid align-top">
                    <td className="py-2 pr-3 font-medium">{c.name}</td>
                    <td className="max-w-48 truncate py-2 pr-3 text-ink-2" title={c.examples.join(', ')}>
                      {c.examples.slice(0, 3).join(', ')}
                    </td>
                    <td className="py-2 pr-3 tabular-nums">{missing ? formatNumber(missing) : 'None'}</td>
                    <td className="py-2 pr-3">
                      <select
                        aria-label={`What is ${c.name}?`}
                        value={c.role}
                        disabled={refreshing}
                        onChange={(e) => props.onRole(c.name, e.target.value)}
                        className="h-8 rounded-md border border-line bg-surface px-2 text-ink"
                      >
                        {ROLES.map((r) => (
                          <option key={r} value={r}>
                            {ROLE_LABEL[r]}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="py-2">
                      <Confidence column={c} />
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h2 className="text-base font-semibold">Repairs that need your OK</h2>
        {profile.suggested_rules.length === 0 ? (
          <p className="mt-1 max-w-prose text-[15px] text-ink-2">Nothing here can be rebuilt with certainty. Blank values will stay blank, and rows missing an amount will be set aside.</p>
        ) : (
          <>
            <p className="mt-1 max-w-prose text-[15px] text-ink-2">These rules fill in blanks using patterns that hold in your data. Nothing is guessed: each one only works out a value when the other columns pin it down exactly. Tick the ones that match your business.</p>
            <ul className="mt-3 space-y-3">
              {profile.suggested_rules.map((r) => (
                <li key={r.id}>
                  <label className="flex cursor-pointer items-start gap-3">
                    <input type="checkbox" className="mt-1 size-4 accent-[var(--series-1)]" checked={confirmed.includes(r.id)} onChange={() => props.onToggle(r.id)} />
                    <span>
                      <span className="block text-[15px]">{r.description}</span>
                      <span className="block text-sm text-ink-2">Would fill about {formatNumber(r.would_fill)} values.</span>
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          </>
        )}
      </Card>

      {error && (
        <p role="alert" className="text-sm font-medium">
          {error}
        </p>
      )}
      <div className="flex gap-3">
        <Button onClick={props.onClean} disabled={refreshing} className="border-transparent bg-series text-white hover:bg-series hover:opacity-90">
          Clean my data
        </Button>
        <Button onClick={props.onBack}>Choose another file</Button>
      </div>
    </div>
  )
}
