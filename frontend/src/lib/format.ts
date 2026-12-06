import type { KpiFormat } from '../api/types'

const whole = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 0 })
const decimal = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2, minimumFractionDigits: 2 })

/** The currency is not known from a CSV, so amounts get no symbol. */
export function formatNumber(value: number): string {
  return Number.isInteger(value) ? whole.format(value) : decimal.format(value)
}

/** Whole units for chart labels, so a column of values lines up. */
export const formatAmount = (value: number) => whole.format(Math.round(value))

export function formatCompact(value: number): string {
  const abs = Math.abs(value)
  if (abs >= 1_000_000) return `${trim(value / 1_000_000)}M`
  if (abs >= 10_000) return `${trim(value / 1_000)}k`
  return whole.format(value)
}
const trim = (n: number) => n.toFixed(1).replace(/\.0$/, '')

export function formatKpi(value: number | string, format: KpiFormat): string {
  if (typeof value === 'string') return value.replace(/\d{4}-\d{2}-\d{2}/g, formatPeriod)
  return format === 'money' ? formatNumber(Math.round(value * 100) / 100) : formatNumber(value)
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
/** "2023-06" -> "Jun 2023"; "2023-06-14" -> "14 Jun 2023"; anything else is returned as is. */
export function formatPeriod(label: string): string {
  const m = /^(\d{4})-(\d{2})(?:-(\d{2}))?$/.exec(label)
  if (!m) return label
  const month = MONTHS[Number(m[2]) - 1]
  if (!month) return label
  return m[3] ? `${Number(m[3])} ${month} ${m[1]}` : `${month} ${m[1]}`
}

/** Short axis label: "2023-06" -> "Jun", with the year added in January. */
export function formatPeriodShort(label: string): string {
  const m = /^(\d{4})-(\d{2})(?:-(\d{2}))?$/.exec(label)
  if (!m) return label
  const month = MONTHS[Number(m[2]) - 1]
  if (!month) return label
  if (m[3]) return `${Number(m[3])} ${month}`
  return m[2] === '01' ? `${month} ${m[1].slice(2)}` : month
}

export const percent = (part: number, whole_: number) => (whole_ > 0 ? (part / whole_) * 100 : 0)
