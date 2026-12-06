import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AskPanel } from './AskPanel'

type Handler = (url: string, init?: RequestInit) => Response | Promise<Response>
const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status })
function mock(enabled: boolean, onAsk?: Handler) {
  const asked: string[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const url = String(input)
    if (url.endsWith('/api/assistant')) return json({ enabled, questions_per_session: 15 })
    if (url.endsWith('/ask')) {
      asked.push(JSON.parse(String(init?.body)).question)
      return onAsk ? onAsk(url, init) : json({ answer: 'Cake earns the most.', description: 'Revenue by Product, highest first, up to 5 rows', measure: 'Revenue', rows: [{ label: 'Cake', value: 120 }, { label: 'Tea', value: 40 }] })
    }
    return json({}, 404)
  })
  return asked
}
afterEach(() => vi.restoreAllMocks())

describe('AskPanel', () => {
  it('says so when the server has no assistant, and offers no input', async () => {
    mock(false)
    render(<AskPanel sessionId="abc" />)
    expect(await screen.findByText(/not switched on/)).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  })

  it('sends the typed question and shows the answer with its numbers', async () => {
    const asked = mock(true)
    render(<AskPanel sessionId="abc" />)
    await userEvent.type(await screen.findByRole('textbox', { name: 'Your question' }), 'best seller?{Enter}')
    expect(await screen.findByText('Cake earns the most.')).toBeInTheDocument()
    expect(asked).toEqual(['best seller?'])
    expect(screen.getByText(/Calculated: Revenue by Product/)).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: 'Your question' })).toHaveValue('')
  })

  it('runs a suggested question when clicked', async () => {
    const asked = mock(true)
    render(<AskPanel sessionId="abc" />)
    await userEvent.click(await screen.findByRole('button', { name: 'What are my best sellers?' }))
    expect(await screen.findByText('Cake earns the most.')).toBeInTheDocument()
    expect(asked).toEqual(['What are my best sellers?'])
  })

  it('shows the server message when a question cannot be answered', async () => {
    mock(true, () => json({ detail: 'I can not predict next month.' }, 422))
    render(<AskPanel sessionId="abc" />)
    await userEvent.type(await screen.findByRole('textbox', { name: 'Your question' }), 'next month?{Enter}')
    expect(await screen.findByRole('alert')).toHaveTextContent('can not predict')
  })

  it('does not send empty questions', async () => {
    const asked = mock(true)
    render(<AskPanel sessionId="abc" />)
    expect(await screen.findByRole('button', { name: 'Ask' })).toBeDisabled()
    expect(asked).toEqual([])
  })
})
