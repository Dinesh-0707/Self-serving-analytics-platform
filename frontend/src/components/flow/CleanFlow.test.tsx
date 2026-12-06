import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import demo from '../../test/demo.json'
import type { Profile } from '../../api/types'
import { checkFile } from '../../api/client'
import { CleanFlow } from './CleanFlow'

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
const cleanResult = {
  session_id: 'abc',
  expires_in_seconds: 1800,
  report: { rows_in: 120, rows_clean: 118, rows_rejected: 2, duplicate_rows_removed: 0, repeated_ids: 0, rules_applied: [], rules_ignored: [], values_recovered: { 'Price from Item': 7 }, rows_without_date: 0, warnings: [] },
  columns: [],
  preview: [],
  files: { 'clean.csv': '/api/clean/abc/files/clean.csv', 'rejected.csv': '/api/clean/abc/files/rejected.csv', 'columns.json': '/api/clean/abc/files/columns.json', 'report.json': '/api/clean/abc/files/report.json' },
}

function mockApi() {
  const calls: { url: string; body?: FormData }[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const url = String(input)
    calls.push({ url, body: init?.body as FormData | undefined })
    const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status })
    if (url.endsWith('/health')) return json({ status: 'ok' })
    if (url.endsWith('/api/profile')) return json(profile)
    if (url.endsWith('/api/clean')) return json(cleanResult, 201)
    if (url.includes('/dashboard')) return json(demo)
    if (url.endsWith('/api/assistant')) return json({ enabled: false, questions_per_session: 15 })
    return json({ detail: 'nope' }, 404)
  })
  return calls
}
const csv = (name = 'sales.csv', body = 'a,b\n1,2\n') => new File([body], name, { type: 'text/csv' })

afterEach(() => vi.restoreAllMocks())

describe('checkFile', () => {
  it('accepts a small csv and rejects the rest with a reason', () => {
    expect(checkFile({ name: 'a.CSV', size: 10 })).toBeNull()
    expect(checkFile({ name: 'a.xlsx', size: 10 })).toMatch(/\.csv/)
    expect(checkFile({ name: 'a.csv', size: 0 })).toMatch(/empty/)
    expect(checkFile({ name: 'a.csv', size: 6 * 1024 * 1024 })).toMatch(/5 MB/)
  })
})

describe('CleanFlow', () => {
  it('walks from upload to review to a cleaned dashboard, sending only confirmed rules', async () => {
    const calls = mockApi()
    render(<CleanFlow />)
    await userEvent.upload(screen.getByTestId('file-input'), csv())
    expect(await screen.findByText(/Check what we found in sales.csv/)).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'What is Amount?' })).toHaveValue('total')

    await userEvent.click(screen.getByRole('checkbox'))
    await userEvent.click(screen.getByRole('button', { name: 'Clean my data' }))

    expect(await screen.findByText('Your data is clean')).toBeInTheDocument()
    expect(await screen.findByTestId('hero')).toHaveTextContent('89,042')
    const cleanCall = calls.find((c) => c.url.endsWith('/api/clean'))!
    expect(cleanCall.body!.get('confirmed_rules')).toBe('["fixed_price:Item->Price"]')
    expect(screen.getByRole('link', { name: /Clean data/ })).toHaveAttribute('href', '/api/clean/abc/files/clean.csv')
  })

  it('sends nothing as confirmed unless the owner ticks it', async () => {
    const calls = mockApi()
    render(<CleanFlow />)
    await userEvent.upload(screen.getByTestId('file-input'), csv())
    await userEvent.click(await screen.findByRole('button', { name: 'Clean my data' }))
    await screen.findByText('Your data is clean')
    expect(calls.find((c) => c.url.endsWith('/api/clean'))!.body!.get('confirmed_rules')).toBe('[]')
  })

  it('re-profiles with the owner correction when a column role changes', async () => {
    const calls = mockApi()
    render(<CleanFlow />)
    await userEvent.upload(screen.getByTestId('file-input'), csv())
    await userEvent.selectOptions(await screen.findByRole('combobox', { name: 'What is Amount?' }), 'other')
    await screen.findByRole('button', { name: 'Clean my data' })
    const profiles = calls.filter((c) => c.url.endsWith('/api/profile'))
    expect(profiles).toHaveLength(2)
    expect(profiles[1].body!.get('role_overrides')).toBe('{"Amount":"other"}')
  })

  it('rejects a non-csv file before sending anything', async () => {
    const calls = mockApi()
    render(<CleanFlow />)
    await userEvent.upload(screen.getByTestId('file-input'), csv('sales.xlsx'), { applyAccept: false })
    expect(await screen.findByRole('alert')).toHaveTextContent('.csv')
    expect(calls).toHaveLength(0)
  })

  it('shows the server message when the file cannot be read', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) =>
      String(input).endsWith('/health') ? new Response('{}') : new Response(JSON.stringify({ detail: 'The file could not be read as a table.' }), { status: 422 }),
    )
    render(<CleanFlow />)
    await userEvent.upload(screen.getByTestId('file-input'), csv())
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be read')
  })

  it('keeps the cleaned file available when only the dashboard fails', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status })
      if (url.endsWith('/health')) return json({})
      if (url.endsWith('/api/profile')) return json(profile)
      if (url.endsWith('/api/clean')) return json(cleanResult, 201)
      return json({ detail: 'No usable amount column.' }, 422)
    })
    render(<CleanFlow />)
    await userEvent.upload(screen.getByTestId('file-input'), csv())
    await userEvent.click(await screen.findByRole('button', { name: 'Clean my data' }))
    expect(await screen.findByText(/dashboard could not be built/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Clean data/ })).toBeInTheDocument()
  })
})
