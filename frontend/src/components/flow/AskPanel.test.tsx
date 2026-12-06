import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { setEngine } from '../../engine/engine'
import { FakeEngine } from '../../test/fakeEngine'
import { AskPanel } from './AskPanel'

const json = (v: unknown) => JSON.stringify(v)
const rows = [{ label: 'Cake', value: 120 }, { label: 'Tea', value: 40 }]

/** Python is faked; Gemini is a fetch to the proxy address. */
function setup({ proxy = true, refuse = false } = {}) {
  vi.stubEnv('VITE_ASSISTANT_URL', proxy ? 'https://proxy.example/ask' : '')
  const engine = new FakeEngine({
    ask_begin: (q) => json({ prompt: `plan ${String(q)}`, schema: {} }),
    ask_finish: () => (refuse ? json({ error: 'I can not predict next month.' }) : json({ description: 'Revenue by Product, highest first, up to 5 rows', measure: 'Revenue', rows, answer_prompt: 'AP', fallback: 'Cake is highest.' })),
  })
  setEngine(engine)
  const sent: string[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (_u, init) => {
    const body = JSON.parse(String(init?.body))
    sent.push(body.prompt)
    return new Response(JSON.stringify({ text: body.schema ? '{"answerable":true}' : 'Cake earns the most.' }))
  })
  return { engine, sent }
}
afterEach(() => {
  vi.unstubAllEnvs()
  vi.restoreAllMocks()
})

describe('AskPanel', () => {
  it('says so when no assistant is configured, and offers no input', async () => {
    setup({ proxy: false })
    render(<AskPanel />)
    expect(await screen.findByText(/not switched on/)).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  })

  it('answers a typed question and shows the numbers behind it', async () => {
    const { sent } = setup()
    render(<AskPanel />)
    await userEvent.type(await screen.findByRole('textbox', { name: 'Your question' }), 'best seller?{Enter}')
    expect(await screen.findByText('Cake earns the most.')).toBeInTheDocument()
    expect(sent).toEqual(['plan best seller?', 'AP'])
    expect(screen.getByText(/Calculated: Revenue by Product/)).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: 'Your question' })).toHaveValue('')
  })

  it('never sends rows to the model: only prompts built by Python are sent', async () => {
    const { sent } = setup()
    render(<AskPanel />)
    await userEvent.click(await screen.findByRole('button', { name: 'What are my best sellers?' }))
    await screen.findByText('Cake earns the most.')
    expect(sent.every((p) => p === 'plan What are my best sellers?' || p === 'AP')).toBe(true)
  })

  it('shows the refusal message when a question cannot be answered', async () => {
    setup({ refuse: true })
    render(<AskPanel />)
    await userEvent.type(await screen.findByRole('textbox', { name: 'Your question' }), 'next month?{Enter}')
    expect(await screen.findByRole('alert')).toHaveTextContent('can not predict')
  })

  it('stops after the per-file limit', async () => {
    setup()
    render(<AskPanel />)
    const box = await screen.findByRole('textbox', { name: 'Your question' })
    for (let i = 0; i < 15; i++) {
      await userEvent.type(box, `q${i}{Enter}`)
      await screen.findAllByText('Cake earns the most.')
    }
    expect(await screen.findByText(/all 15 questions/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ask' })).toBeDisabled()
  })

  it('does not send empty questions', async () => {
    setup()
    render(<AskPanel />)
    expect(await screen.findByRole('button', { name: 'Ask' })).toBeDisabled()
  })
})
