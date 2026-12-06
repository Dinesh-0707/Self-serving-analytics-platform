// Run with: node --test worker/gemini-proxy.test.mjs
import assert from 'node:assert/strict'
import { afterEach, beforeEach, test } from 'node:test'
import worker from './gemini-proxy.js'

const env = { GEMINI_API_KEY: 'secret', ALLOWED_ORIGINS: 'https://app.pages.dev, https://other.dev/' }
const realFetch = globalThis.fetch
let upstream
beforeEach(() => {
  upstream = []
  globalThis.fetch = async (url, init) => {
    upstream.push({ url: String(url), init })
    return new Response(JSON.stringify({ candidates: [{ content: { parts: [{ text: 'hello' }] } }] }))
  }
})
afterEach(() => {
  globalThis.fetch = realFetch
})

let n = 0
const call = (body, { origin = 'https://app.pages.dev', method = 'POST', ip = `1.1.1.${++n}`, e = env } = {}) =>
  worker.fetch(new Request('https://proxy.example/ask', { method, headers: { Origin: origin, 'CF-Connecting-IP': ip, 'Content-Type': 'application/json' }, body: method === 'POST' ? (typeof body === 'string' ? body : JSON.stringify(body)) : undefined }), e)

test('forwards the prompt with the key in a header and returns only the text', async () => {
  const res = await call({ prompt: 'hi', schema: { type: 'object' } })
  assert.equal(res.status, 200)
  assert.deepEqual(await res.json(), { text: 'hello' })
  const { url, init } = upstream[0]
  assert.ok(!url.includes('secret'))
  assert.equal(init.headers['x-goog-api-key'], 'secret')
  const sent = JSON.parse(init.body)
  assert.equal(sent.generationConfig.responseMimeType, 'application/json')
  assert.equal(res.headers.get('Access-Control-Allow-Origin'), 'https://app.pages.dev')
})

test('a plain-text request sends no schema', async () => {
  await call({ prompt: 'hi', schema: null })
  assert.equal(JSON.parse(upstream[0].init.body).generationConfig.responseSchema, undefined)
})

test('refuses sites that are not on the list, without calling Google', async () => {
  const res = await call({ prompt: 'hi' }, { origin: 'https://evil.example' })
  assert.equal(res.status, 403)
  assert.equal(res.headers.get('Access-Control-Allow-Origin'), null)
  assert.equal(upstream.length, 0)
})

test('answers the browser preflight only for allowed sites', async () => {
  assert.equal((await call('', { method: 'OPTIONS' })).status, 204)
  assert.equal((await call('', { method: 'OPTIONS', origin: 'https://evil.example' })).status, 403)
  assert.equal((await call({ prompt: 'x' }, { origin: 'https://other.dev' })).status, 200) // trailing slash in the list is tolerated
})

test('rejects empty, huge and malformed requests', async () => {
  assert.equal((await call({ prompt: '' })).status, 400)
  assert.equal((await call({ prompt: 'x'.repeat(12_001) })).status, 400)
  assert.equal((await call({ prompt: 'x', schema: 'nope' })).status, 400)
  assert.equal((await call({ prompt: 'x', schema: { a: 'y'.repeat(7000) } })).status, 400)
  assert.equal((await call('{not json')).status, 400)
  assert.equal(upstream.length, 0)
})

test('limits how fast one visitor can call', async () => {
  const codes = []
  for (let i = 0; i < 14; i++) codes.push((await call({ prompt: 'x' }, { ip: '9.9.9.9' })).status)
  assert.equal(codes.filter((c) => c === 200).length, 12)
  assert.equal(codes.at(-1), 429)
  assert.equal((await call({ prompt: 'x' }, { ip: '8.8.8.8' })).status, 200)
})

test('turns Google problems into readable messages and never leaks details', async () => {
  globalThis.fetch = async () => new Response('{"error":{"message":"API key not valid: secret"}}', { status: 400 })
  const res = await call({ prompt: 'x' })
  const text = JSON.stringify(await res.json())
  assert.equal(res.status, 502)
  assert.ok(!text.includes('secret'))
  globalThis.fetch = async () => new Response('{}', { status: 429 })
  assert.equal((await call({ prompt: 'x' })).status, 429)
  globalThis.fetch = async () => new Response('{"candidates":[]}')
  assert.equal((await call({ prompt: 'x' })).status, 502)
  globalThis.fetch = async () => {
    throw new Error('network')
  }
  assert.equal((await call({ prompt: 'x' })).status, 502)
})

test('says so when the key is missing', async () => {
  assert.equal((await call({ prompt: 'x' }, { e: { ALLOWED_ORIGINS: env.ALLOWED_ORIGINS } })).status, 503)
})
