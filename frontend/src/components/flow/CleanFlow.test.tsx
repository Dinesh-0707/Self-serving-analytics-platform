import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import demo from '../../test/demo.json'
import type { Profile } from '../../api/types'
import { setEngine } from '../../engine/engine'
import { FakeEngine } from '../../test/fakeEngine'
import { CleanFlow } from './CleanFlow'

const json = (v: unknown) => JSON.stringify(v)
const profile: Profile = {
  rows: 120,
  columns: [
    { name: 'When', type: 'date', empty: 0, placeholders: {}, unique: 100, examples: ['2024-01-01'], role: 'date', role_confidence: 'high', role_reason: '' },
    { name: 'Amount', type: 'number', empty: 3, placeholders: { ERROR: 2 }, unique: 50, examples: ['4.5'], role: 'total', role_confidence: 'medium', role_reason: '' },
  ],
  suggested_rules: [{ id: 'fixed_price:Item->Price', kind: 'fixed_price_per_item', description: 'Each Item always has the same Price.', would_fill: 7, requires_confirmation: true }],
  summary: { empty_cells: 3, placeholder_cells: 2, columns_without_role: [] },
  warnings: [],
}
const cleaned = {
  report: { rows_in: 120, rows_clean: 118, rows_rejected: 2, duplicate_rows_removed: 0, repeated_ids: 0, rules_applied: [], rules_ignored: [], values_recovered: { 'Price from Item': 7 }, rows_without_date: 0, warnings: [] },
  columns: [],
  preview: [],
  files: ['clean.csv', 'rejected.csv', 'columns.json', 'report.json'],
}
const csv = (name = 'sales.csv') => new File(['a,b\n1,2\n'], name, { type: 'text/csv' })
const engine = (over = {}) => new FakeEngine({ profile: () => json(profile), clean: () => json(cleaned), build_dashboard: () => json(demo), ...over })

beforeEach(() => vi.stubEnv('VITE_ASSISTANT_URL', ''))
afterEach(() => {
  vi.unstubAllEnvs()
  vi.restoreAllMocks()
})

describe('CleanFlow', () => {
  it('walks from upload to review to a cleaned dashboard, sending only confirmed rules', async () => {
    const e = engine()
    setEngine(e)
    render(<CleanFlow />)
    await userEvent.upload(screen.getByTestId('file-input'), csv())
    expect(await screen.findByText(/Check what we found in sales.csv/)).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'What is Amount?' })).toHaveValue('total')

    await userEvent.click(screen.getByRole('checkbox'))
    await userEvent.click(screen.getByRole('button', { name: 'Clean my data' }))

    expect(await screen.findByText('Your data is clean')).toBeInTheDocument()
    expect(await screen.findByTestId('hero')).toHaveTextContent('89,042')
    expect(e.callsTo('clean')[0].args[1]).toBe('["fixed_price:Item->Price"]')
    expect(screen.getByRole('button', { name: /Clean data/ })).toBeInTheDocument()
  })

  it('sends nothing as confirmed unless the owner ticks it', async () => {
    const e = engine()
    setEngine(e)
    render(<CleanFlow />)
    await userEvent.upload(screen.getByTestId('file-input'), csv())
    await userEvent.click(await screen.findByRole('button', { name: 'Clean my data' }))
    await screen.findByText('Your data is clean')
    expect(e.callsTo('clean')[0].args[1]).toBe('[]')
  })

  it('re-profiles with the owner correction when a column role changes', async () => {
    const e = engine()
    setEngine(e)
    render(<CleanFlow />)
    await userEvent.upload(screen.getByTestId('file-input'), csv())
    await userEvent.selectOptions(await screen.findByRole('combobox', { name: 'What is Amount?' }), 'other')
    await screen.findByRole('button', { name: 'Clean my data' })
    const calls = e.callsTo('profile')
    expect(calls).toHaveLength(2)
    expect(calls[1].args[1]).toBe('{"Amount":"other"}')
  })

  it('rejects a non-csv file before the engine is touched', async () => {
    const e = engine()
    setEngine(e)
    render(<CleanFlow />)
    await userEvent.upload(screen.getByTestId('file-input'), csv('sales.xlsx'), { applyAccept: false })
    expect(await screen.findByRole('alert')).toHaveTextContent('.csv')
    expect(e.calls).toHaveLength(0)
  })

  it('shows the engine message when the file cannot be read', async () => {
    setEngine(engine({ profile: () => json({ error: 'The file could not be read as a table.' }) }))
    render(<CleanFlow />)
    await userEvent.upload(screen.getByTestId('file-input'), csv())
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be read')
  })

  it('explains it when Python itself cannot start', async () => {
    const e = engine()
    e.failToStart = 'The analysis engine could not start: network error'
    setEngine(e)
    render(<CleanFlow />)
    await userEvent.upload(screen.getByTestId('file-input'), csv())
    expect(await screen.findByRole('alert')).toHaveTextContent('could not start')
  })

  it('keeps the cleaned file available when only the dashboard fails', async () => {
    setEngine(engine({ build_dashboard: () => json({ error: 'No usable amount column.' }) }))
    render(<CleanFlow />)
    await userEvent.upload(screen.getByTestId('file-input'), csv())
    await userEvent.click(await screen.findByRole('button', { name: 'Clean my data' }))
    expect(await screen.findByText(/dashboard could not be built/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Clean data/ })).toBeInTheDocument()
  })
})
