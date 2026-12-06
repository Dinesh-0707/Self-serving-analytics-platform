import { ApiError, getJson, waitForServer } from './client'

const ok = (body: unknown) => Promise.resolve(new Response(JSON.stringify(body), { status: 200 }))

describe('getJson', () => {
  it('returns parsed JSON', async () => {
    expect(await getJson('/x', { fetchFn: () => ok({ a: 1 }) })).toEqual({ a: 1 })
  })
  it('surfaces the server detail message', async () => {
    const fetchFn = () => Promise.resolve(new Response(JSON.stringify({ detail: 'File too big' }), { status: 413 }))
    await expect(getJson('/x', { fetchFn })).rejects.toMatchObject({ message: 'File too big', status: 413 })
  })
  it('falls back to a plain message when the body is not JSON', async () => {
    const fetchFn = () => Promise.resolve(new Response('boom', { status: 500 }))
    await expect(getJson('/x', { fetchFn })).rejects.toMatchObject({ message: 'The server answered 500.' })
  })
  it('turns a network failure into a readable error', async () => {
    const fetchFn = () => Promise.reject(new TypeError('failed'))
    await expect(getJson('/x', { fetchFn })).rejects.toBeInstanceOf(ApiError)
  })
})

describe('waitForServer', () => {
  it('retries until the server answers and reports slowness once', async () => {
    let calls = 0
    const fetchFn = () => (++calls < 3 ? Promise.reject(new TypeError('asleep')) : ok({ status: 'ok' }))
    const onSlow = vi.fn()
    await waitForServer({ fetchFn, onSlow, sleep: () => Promise.resolve() })
    expect(calls).toBe(3)
    expect(onSlow).toHaveBeenCalledTimes(1)
  })
  it('gives up after the maximum wait', async () => {
    const fetchFn = () => Promise.reject(new TypeError('asleep'))
    await expect(waitForServer({ fetchFn, maxWaitMs: 0, sleep: () => Promise.resolve() })).rejects.toThrow(/did not wake up/)
  })
})
