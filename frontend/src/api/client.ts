import type { Answer, AssistantStatus, CleanResult, Dashboard, Profile } from './types'

/** Empty in development (Vite proxies /api). Set VITE_API_URL for a deployed API. */
export const API_BASE: string = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')

export class ApiError extends Error {
  status: number
  constructor(message: string, status = 0) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

type FetchFn = typeof fetch

interface RequestOptions {
  signal?: AbortSignal
  timeoutMs?: number
  fetchFn?: FetchFn
}

/** GET a JSON document. Every failure becomes an ApiError with a message a person can act on. */
export function getJson<T>(path: string, { signal, timeoutMs = 30_000, fetchFn }: RequestOptions = {}): Promise<T> {
  return request<T>(path, {}, { signal, timeoutMs, fetchFn })
}

async function request<T>(path: string, init: RequestInit, { signal, timeoutMs = 30_000, fetchFn }: RequestOptions): Promise<T> {
  const doFetch = fetchFn ?? fetch
  const timeout = new AbortController()
  const timer = setTimeout(() => timeout.abort(), timeoutMs)
  const onAbort = () => timeout.abort()
  signal?.addEventListener('abort', onAbort)
  try {
    const response = await doFetch(`${API_BASE}${path}`, { ...init, signal: timeout.signal })
    if (!response.ok) {
      let detail = ''
      try {
        detail = (await response.json())?.detail ?? ''
      } catch {
        /* the body was not JSON */
      }
      throw new ApiError(typeof detail === 'string' && detail ? detail : `The server answered ${response.status}.`, response.status)
    }
    return (await response.json()) as T
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (signal?.aborted) throw error
    if (timeout.signal.aborted) throw new ApiError('The server took too long to answer.')
    throw new ApiError('Could not reach the server.')
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', onAbort)
  }
}

interface WaitOptions {
  signal?: AbortSignal
  /** Give up after this long. Free hosts can take a minute to wake up. */
  maxWaitMs?: number
  /** Called once if the first answer is slow, so the page can explain the wait. */
  onSlow?: () => void
  slowAfterMs?: number
  fetchFn?: FetchFn
  sleep?: (ms: number) => Promise<void>
}

const defaultSleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))

/**
 * Wake the API and wait until it answers. Free hosting puts idle servers to sleep, and the
 * first request after a long gap can take a minute. Keep asking, and say so if it is slow.
 */
export async function waitForServer({
  signal,
  maxWaitMs = 120_000,
  onSlow,
  slowAfterMs = 2_000,
  fetchFn,
  sleep = defaultSleep,
}: WaitOptions = {}): Promise<void> {
  const started = Date.now()
  let announced = false
  const slowTimer = setTimeout(() => {
    announced = true
    onSlow?.()
  }, slowAfterMs)
  try {
    for (;;) {
      try {
        await getJson('/health', { signal, timeoutMs: 8_000, fetchFn })
        return
      } catch (error) {
        if (signal?.aborted) throw error
        if (Date.now() - started >= maxWaitMs) throw new ApiError('The server did not wake up in time. Please try again in a minute.')
        if (!announced) {
          announced = true
          onSlow?.()
        }
        await sleep(2_000)
      }
    }
  } finally {
    clearTimeout(slowTimer)
  }
}

/** POST a multipart form (file plus small JSON fields). Same error handling as getJson. */
export async function postForm<T>(path: string, form: FormData, { signal, timeoutMs = 60_000, fetchFn }: RequestOptions = {}): Promise<T> {
  return request<T>(path, { method: 'POST', body: form }, { signal, timeoutMs, fetchFn })
}

export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024

/** Check a chosen file before sending it. Returns a message, or null when the file is fine. */
export function checkFile(file: { name: string; size: number }): string | null {
  if (!file.name.toLowerCase().endsWith('.csv')) return 'Please choose a .csv file. In Excel, use File, Save As, CSV.'
  if (file.size === 0) return 'That file is empty.'
  if (file.size > MAX_UPLOAD_BYTES) return 'That file is larger than 5 MB. Try a smaller date range.'
  return null
}

export interface ProfileInput {
  file: File
  roleOverrides?: Record<string, string>
}
export function fetchProfile({ file, roleOverrides = {} }: ProfileInput, options?: RequestOptions) {
  const form = new FormData()
  form.append('file', file)
  form.append('role_overrides', JSON.stringify(roleOverrides))
  return postForm<Profile>('/api/profile', form, options)
}

export interface CleanInput extends ProfileInput {
  confirmedRules: string[]
}
export function runClean({ file, roleOverrides = {}, confirmedRules }: CleanInput, options?: RequestOptions) {
  const form = new FormData()
  form.append('file', file)
  form.append('role_overrides', JSON.stringify(roleOverrides))
  form.append('confirmed_rules', JSON.stringify(confirmedRules))
  return postForm<CleanResult>('/api/clean', form, options)
}

export const fetchCleanDashboard = (sessionId: string, options?: RequestOptions) => getJson<Dashboard>(`/api/clean/${encodeURIComponent(sessionId)}/dashboard`, options)

/** Where the browser can download one of the four result files. */
export const fileUrl = (path: string) => `${API_BASE}${path}`

export const fetchAssistantStatus = (options?: RequestOptions) => getJson<AssistantStatus>('/api/assistant', options)

export const askQuestion = (sessionId: string, question: string, options?: RequestOptions) =>
  request<Answer>(
    `/api/clean/${encodeURIComponent(sessionId)}/ask`,
    { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question }) },
    { timeoutMs: 60_000, ...options },
  )

export const fetchDemo = (options?: RequestOptions) => getJson<Dashboard>('/api/demo', options)
