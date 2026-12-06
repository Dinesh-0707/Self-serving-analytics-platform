import { FakeEngine } from '../test/fakeEngine'
import { ApiError, askQuestion, checkFile, downloadResultFile, fetchCleanDashboard, fetchProfile, runClean, type ModelCall } from './client'

const json = (v: unknown) => JSON.stringify(v)
const csv = new File(['a,b\n1,2\n'], 'sales.csv', { type: 'text/csv' })

describe('checkFile', () => {
  it('accepts a small csv and rejects the rest with a reason', () => {
    expect(checkFile({ name: 'a.CSV', size: 10 })).toBeNull()
    expect(checkFile({ name: 'a.xlsx', size: 10 })).toMatch(/\.csv/)
    expect(checkFile({ name: 'a.csv', size: 0 })).toMatch(/empty/)
    expect(checkFile({ name: 'a.csv', size: 6 * 1024 * 1024 })).toMatch(/5 MB/)
  })
})

describe('engine calls', () => {
  it('sends file bytes and JSON arguments to Python and parses the reply', async () => {
    const engine = new FakeEngine({ profile: () => json({ rows: 1, columns: [] }) })
    expect(await fetchProfile({ file: csv, roleOverrides: { When: 'date' } }, engine)).toEqual({ rows: 1, columns: [] })
    const [bytes, overrides] = engine.callsTo('profile')[0].args
    expect(bytes).toBeInstanceOf(Uint8Array)
    expect(overrides).toBe('{"When":"date"}')
  })

  it('passes confirmed rules to the cleaner and nothing else as confirmed', async () => {
    const engine = new FakeEngine({ clean: () => json({ report: {}, columns: [], preview: [], files: [] }) })
    await runClean({ file: csv, confirmedRules: ['r1'] }, engine)
    const args = engine.callsTo('clean')[0].args
    expect(args.slice(1)).toEqual(['["r1"]', '{}', '[]'])
  })

  it('turns an engine error into an ApiError with the same message', async () => {
    const engine = new FakeEngine({ build_dashboard: () => json({ error: 'None of the rows have a usable amount.' }) })
    await expect(fetchCleanDashboard(engine)).rejects.toMatchObject({ message: 'None of the rows have a usable amount.' })
    await expect(fetchCleanDashboard(new FakeEngine({ build_dashboard: () => 'not json' }))).rejects.toBeInstanceOf(ApiError)
  })
})

describe('downloadResultFile', () => {
  it('saves the file text as a download without any network call', async () => {
    const created: Blob[] = []
    URL.createObjectURL = vi.fn((b: Blob | MediaSource) => (created.push(b as Blob), 'blob:x'))
    URL.revokeObjectURL = vi.fn()
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    await downloadResultFile('clean.csv', new FakeEngine({ get_file: (name) => `contents of ${String(name)}` }))
    expect(click).toHaveBeenCalledOnce()
    expect(await created[0].text()).toBe('contents of clean.csv')
    expect(fetchSpy).not.toHaveBeenCalled()
    vi.restoreAllMocks()
  })
})

describe('askQuestion', () => {
  const finished = { description: 'Revenue by Item', measure: 'Revenue', rows: [{ label: 'Salad', value: 19095 }], answer_prompt: 'AP', fallback: 'Salad leads.' }
  const engine = () => new FakeEngine({ ask_begin: () => json({ prompt: 'PLAN?', schema: { type: 'object' } }), ask_finish: () => json(finished) })

  it('runs the model twice, with Python checking the plan in between', async () => {
    const calls: string[] = []
    const model: ModelCall = async (prompt, schema) => {
      calls.push(prompt + (schema ? '+schema' : ''))
      return schema ? '{"answerable":true}' : 'Salad earns the most.'
    }
    const e = engine()
    const out = await askQuestion('best seller?', e, model)
    expect(calls).toEqual(['PLAN?+schema', 'AP'])
    expect(e.callsTo('ask_finish')[0].args).toEqual(['best seller?', '{"answerable":true}'])
    expect(out).toMatchObject({ answer: 'Salad earns the most.', description: 'Revenue by Item' })
  })

  it('falls back to the plain summary when the wording step fails', async () => {
    const model: ModelCall = async (_p, schema) => {
      if (schema) return '{}'
      throw new ApiError('busy')
    }
    expect((await askQuestion('q', engine(), model)).answer).toBe('Salad leads.')
  })

  it('stops with the refusal when Python rejects the plan, and never runs a second model call', async () => {
    const model = vi.fn<ModelCall>(async () => '{"answerable":false}')
    const e = new FakeEngine({ ask_begin: () => json({ prompt: 'P', schema: {} }), ask_finish: () => json({ error: 'I can not predict next month.' }) })
    await expect(askQuestion('next month?', e, model)).rejects.toMatchObject({ message: 'I can not predict next month.' })
    expect(model).toHaveBeenCalledTimes(1)
  })

  it('does not call the model at all for an invalid question', async () => {
    const model = vi.fn<ModelCall>()
    await expect(askQuestion('', new FakeEngine({ ask_begin: () => json({ error: 'Type a question first.' }) }), model)).rejects.toThrow('Type a question first.')
    expect(model).not.toHaveBeenCalled()
  })
})
