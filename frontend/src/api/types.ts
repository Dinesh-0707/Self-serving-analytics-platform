/** The shape of what the API returns for a dashboard. Mirrors pipeline/dashboard.py. */

export type KpiFormat = 'money' | 'number' | 'text'

export interface Kpi {
  id: string
  label: string
  value: number | string
  format: KpiFormat
}

export interface ChartPoint {
  label: string
  value: number
  units?: number
}

export type ChartKind = 'line' | 'bar' | 'bar_horizontal' | 'donut'

export interface Chart {
  id: string
  title: string
  type: ChartKind
  column?: string
  /** For ranked charts: the whole the shown rows are a part of (the rows may be a top-N). */
  total?: number
  total_items?: number
  data: ChartPoint[]
}

export interface Dashboard {
  measure: 'Revenue' | 'Transactions'
  kpis: Kpi[]
  charts: Chart[]
  insights: string[]
  notes: string[]
  skipped: { what: string; reason: string }[]
  columns_used: Record<string, string>
  data_quality: {
    rows: number
    rows_with_amount: number
    rows_without_date: number
    unknown_share: Record<string, number>
  }
  /** Present on the demo: what Stage 1 did to the raw file. */
  cleaning?: {
    rows_in: number
    rows_clean: number
    rows_rejected: number
    values_recovered: Record<string, number>
  }
}

/* ---------- Stage 1: profile and clean ---------- */

export const ROLES = ['date', 'total', 'unit price', 'quantity', 'item', 'payment', 'location', 'customer', 'id', 'other'] as const
export type Role = (typeof ROLES)[number]

export interface ProfileColumn {
  name: string
  type: string
  empty: number
  placeholders: Record<string, number>
  unique: number
  examples: string[]
  role: Role
  role_confidence: 'high' | 'medium' | 'low' | string
  role_reason: string
}

export interface SuggestedRule {
  id: string
  kind: string
  description: string
  would_fill: number
  requires_confirmation: boolean
}

export interface Profile {
  rows: number
  columns: ProfileColumn[]
  suggested_rules: SuggestedRule[]
  summary: { empty_cells: number; placeholder_cells: number; columns_without_role: string[] }
  warnings: string[]
}

export interface CleanReport {
  rows_in: number
  rows_clean: number
  rows_rejected: number
  duplicate_rows_removed: number
  repeated_ids: number
  rules_applied: string[]
  rules_ignored: string[]
  values_recovered: Record<string, number>
  rows_without_date: number
  warnings: string[]
}

export type ResultFileName = 'clean.csv' | 'rejected.csv' | 'columns.json' | 'report.json'

export interface CleanResult {
  report: CleanReport
  columns: { name: string; type: string; role: string; role_confidence: string }[]
  preview: Record<string, string | number | null>[]
  files: ResultFileName[]
}

/* ---------- Assistant ---------- */

export interface AssistantStatus {
  enabled: boolean
  questions_per_session: number
}

/** The first message to the model, and the schema its reply must follow. */
export interface AskPlanRequest {
  prompt: string
  schema: Record<string, unknown>
}

export interface Answer {
  answer: string
  /** What was calculated, written by the server (not the model), so it can be trusted as a description. */
  description: string
  measure: string
  rows: { label: string; value: number | null }[]
}
