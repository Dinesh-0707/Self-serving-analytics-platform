import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import demo from './test/demo.json'
import App from './App'
import { Dashboard } from './components/Dashboard'
import type { Dashboard as D } from './api/types'
import { setEngine } from './engine/engine'
import { FakeEngine } from './test/fakeEngine'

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
  it('shows the pre-built demo instantly, with no Python involved', async () => {
    const engine = new FakeEngine()
    setEngine(engine)
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response(JSON.stringify(demo)))
    render(<App />)
    expect(await screen.findByTestId('hero')).toHaveTextContent('89,042')
    expect(engine.calls).toHaveLength(0)
  })
  it('shows an error with a retry button when the demo cannot load', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response('no', { status: 500 }))
    render(<App />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the demo')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
  it('starts loading Python only when the upload tab is opened', async () => {
    const engine = new FakeEngine()
    const ready = vi.spyOn(engine, 'ready')
    setEngine(engine)
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response(JSON.stringify(demo)))
    render(<App />)
    await screen.findByTestId('hero')
    expect(ready).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Your data' }))
    expect(ready).toHaveBeenCalledOnce()
  })
})
