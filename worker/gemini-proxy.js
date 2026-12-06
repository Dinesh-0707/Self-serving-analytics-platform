// A tiny free Cloudflare Worker that keeps the Gemini API key off the web page.
//
// The page sends { prompt, schema } and gets back { text }. It never sees the key.
// Settings (Worker > Settings > Variables and Secrets):
//   GEMINI_API_KEY   (secret)  your key from https://aistudio.google.com/apikey
//   ALLOWED_ORIGINS  (text)    your site address(es), comma separated, e.g. https://my-app.pages.dev
//   GEMINI_MODEL     (text, optional) defaults to gemini-flash-latest
//
// Protection, from cheapest to strongest: only listed websites may call it, prompts are
// size-capped, each visitor gets a few calls a minute, and Google's own free-tier quota is
// the hard ceiling. Nothing is stored or logged.

const MAX_PROMPT_CHARS = 12_000
const MAX_SCHEMA_CHARS = 6_000
const CALLS_PER_MINUTE = 12
const DEFAULT_MODEL = 'gemini-flash-latest'
const hits = new Map() // visitor -> recent call times (kept in memory only)

function json(body, status, origin) {
  const headers = { 'Content-Type': 'application/json' }
  if (origin) Object.assign(headers, { 'Access-Control-Allow-Origin': origin, Vary: 'Origin' })
  return new Response(JSON.stringify(body), { status, headers })
}

function allowedOrigin(request, env) {
  const origin = request.headers.get('Origin') || ''
  const list = String(env.ALLOWED_ORIGINS || '')
    .split(',')
    .map((s) => s.trim().replace(/\/$/, ''))
    .filter(Boolean)
  return list.includes(origin) ? origin : null
}

function tooMany(visitor, now) {
  const recent = (hits.get(visitor) || []).filter((t) => now - t < 60_000)
  if (recent.length >= CALLS_PER_MINUTE) {
    hits.set(visitor, recent)
    return true
  }
  recent.push(now)
  hits.set(visitor, recent)
  if (hits.size > 5_000) hits.clear() // never grow without bound
  return false
}

export default {
  async fetch(request, env) {
    const origin = allowedOrigin(request, env)
    if (request.method === 'OPTIONS') {
      return new Response(null, {
        status: origin ? 204 : 403,
        headers: origin ? { 'Access-Control-Allow-Origin': origin, 'Access-Control-Allow-Methods': 'POST, OPTIONS', 'Access-Control-Allow-Headers': 'Content-Type', 'Access-Control-Max-Age': '86400', Vary: 'Origin' } : {},
      })
    }
    if (!origin) return json({ error: 'This site is not allowed to use the assistant.' }, 403)
    if (request.method !== 'POST') return json({ error: 'Use POST.' }, 405, origin)
    if (!env.GEMINI_API_KEY) return json({ error: 'The assistant is not set up yet.' }, 503, origin)

    const visitor = request.headers.get('CF-Connecting-IP') || 'unknown'
    if (tooMany(visitor, Date.now())) return json({ error: 'You are asking too fast. Please wait a minute.' }, 429, origin)

    let body
    try {
      body = await request.json()
    } catch {
      return json({ error: 'The request was not valid JSON.' }, 400, origin)
    }
    const { prompt, schema } = body ?? {}
    if (typeof prompt !== 'string' || !prompt.trim() || prompt.length > MAX_PROMPT_CHARS) return json({ error: 'The question is empty or too long.' }, 400, origin)
    if (schema !== null && schema !== undefined && (typeof schema !== 'object' || JSON.stringify(schema).length > MAX_SCHEMA_CHARS)) return json({ error: 'The answer format is not valid.' }, 400, origin)

    const generationConfig = { temperature: 0 }
    if (schema) Object.assign(generationConfig, { responseMimeType: 'application/json', responseSchema: schema })
    const model = env.GEMINI_MODEL || DEFAULT_MODEL
    let upstream
    try {
      upstream = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`, {
        method: 'POST',
        // the key travels in a header, never in a URL
        headers: { 'Content-Type': 'application/json', 'x-goog-api-key': env.GEMINI_API_KEY },
        body: JSON.stringify({ contents: [{ role: 'user', parts: [{ text: prompt }] }], generationConfig }),
      })
    } catch {
      return json({ error: 'The assistant could not be reached. Please try again.' }, 502, origin)
    }
    if (upstream.status === 429) return json({ error: 'The assistant is busy right now (free-tier limit). Please try again in a minute.' }, 429, origin)
    if (!upstream.ok) return json({ error: 'The assistant had a problem. Please try again.' }, 502, origin)
    try {
      const data = await upstream.json()
      const text = data.candidates[0].content.parts[0].text
      if (typeof text !== 'string') throw new Error('no text')
      return json({ text }, 200, origin)
    } catch {
      return json({ error: 'The assistant gave an answer I could not read. Please try again.' }, 502, origin)
    }
  },
}
