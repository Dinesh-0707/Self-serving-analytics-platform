import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import demo from './test/demo.json'
import App from './App'
import { Dashboard } from './components/Dashboard'
import type { Dashboard as D } from './api/types'

const data = demo as unknown as D

afterEach(() => vi.restoreAllMocks())

describe('Dashboard', () => {
  it('shows the total as the hero number and the insights', () => {
    render(<Dashboard data={data} />)
    expect(screen.getByTestId('hero')).toHaveTextContent('89,042')
    expect(screen.getByText(/Best month: 2023-06/)).toBeInTheDocument()
  })
  it('draws donut charts as ranked bars and says when a list is a top-N', () => {
    const trimmed: D = { ...data, charts: data.charts.map((c) => (c.id === 'top_items' ? { ...c, data: c.data.slice(0, 5) } : c)) }
    render(<Dashboard data={trimmed} />)
    expect(screen.getByRole('list', { name: 'Revenue by Payment Method' })).toBeInTheDocument()
    expect(screen.getByText('Top 5 of 8')).toBeInTheDocument()
  })
  it('offers a table twin with the same numbers', async () => {
    render(<Dashboard data={data} />)
    const card = screen.getByRole('region', { name: 'Top items by revenue' })
    await userEvent.click(within(card).getByRole('button', { name: 'table' }))
    expect(within(card).getByRole('table')).toBeInTheDocument()
    expect(within(card).getByText('19,095')).toBeInTheDocument()
  })
  it('explains the cleaning that was done', () => {
    render(<Dashboard data={data} />)
    expect(screen.getByText(/10,000 rows/)).toBeInTheDocument()
  })
})

describe('App', () => {
  it('loads the demo from the API', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) =>
      String(input).endsWith('/health') ? new Response('{"status":"ok"}') : new Response(JSON.stringify(demo)),
    )
    render(<App />)
    expect(await screen.findByTestId('hero')).toHaveTextContent('89,042')
  })
  it('shows an error with a retry button when the API answers badly', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) =>
      String(input).endsWith('/health') ? new Response('{"status":"ok"}') : new Response(JSON.stringify({ detail: 'Demo data is missing.' }), { status: 500 }),
    )
    render(<App />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Demo data is missing.')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})
