import { getEngine, type Engine } from '../engine/engine'
import type { EngineStage } from '../engine/protocol'
import { ApiError } from './errors'
import type { Answer, AskPlanRequest, AssistantStatus, CleanResult, Dashboard, Profile, ResultFileName } from './types'

export { ApiError }

export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024

/** Check a chosen file before reading it. Returns a message, or null when the file is fine. */
export function checkFile(file: { name: string; size: number }): string | null {
  if (!file.name.toLowerCase().endsWith('.csv')) return 'Please choose a .csv file. In Excel, use File, Save As, CSV.'
  if (file.size === 0) return 'That file is empty.'
  if (file.size > MAX_UPLOAD_BYTES) return 'That file is larger than 5 MB. Try a smaller date range.'
  return null
}

/** Every engine reply is JSON; a failure looks like {"error": "message"}. */
function parse<T>(text: string): T {
  let value: unknown
  try {
    value = JSON.parse(text)
  } catch {
    throw new ApiError('The analysis engine gave an answer I could not read.')
  }
  if (value && typeof value === 'object' && 'error' in value) throw new ApiError(String((value as { error: unknown }).error), 422)
  return value as T
}

/** Load the in-browser engine (the first visit downloads Python, then it is cached). */
export function waitForEngine(onStage?: (stage: EngineStage) => void, engine: Engine = getEngine()) {
  return engine.ready(onStage)
}

async function bytesOf(file: File): Promise<Uint8Array> {
  return new Uint8Array(await file.arrayBuffer())
}

export interface ProfileInput {
  file: File
  roleOverrides?: Record<string, string>
}
export async function fetchProfile({ file, roleOverrides = {} }: ProfileInput, engine: Engine = getEngine()): Promise<Profile> {
  return parse<Profile>(await engine.call('profile', await bytesOf(file), JSON.stringify(roleOverrides)))
}

export interface CleanInput extends ProfileInput {
  confirmedRules: string[]
}
export async function runClean({ file, roleOverrides = {}, confirmedRules }: CleanInput, engine: Engine = getEngine()): Promise<CleanResult> {
  return parse<CleanResult>(await engine.call('clean', await bytesOf(file), JSON.stringify(confirmedRules), JSON.stringify(roleOverrides), '[]'))
}

/** Dashboard for the file cleaned most recently. */
export async function fetchCleanDashboard(engine: Engine = getEngine()): Promise<Dashboard> {
  return parse<Dashboard>(await engine.call('build_dashboard'))
}

/** Hand one of the four result files to the browser as a download. Nothing is uploaded anywhere. */
export async function downloadResultFile(name: ResultFileName, engine: Engine = getEngine()): Promise<void> {
  const text = await engine.call('get_file', name)
  const type = name.endsWith('.json') ? 'application/json' : 'text/csv'
  const url = URL.createObjectURL(new Blob([text], { type }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

/** The demo is a pre-built file, so it appears instantly with no Python. Regenerate: python pipeline/make_demo.py */
export async function fetchDemo(signal?: AbortSignal): Promise<Dashboard> {
  let response: Response
  try {
    response = await fetch(`${import.meta.env.BASE_URL}demo.json`, { signal })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError('Could not load the demo.')
  }
  if (!response.ok) throw new ApiError('Could not load the demo.')
  return (await response.json()) as Dashboard
}

/* ---------- Assistant ---------- */

/**
 * The Gemini key never reaches the browser. The page talks to a small proxy (see /worker) that
 * holds the key. Without VITE_ASSISTANT_URL the chat box is hidden.
 */
const assistantUrl = (): string => String(import.meta.env.VITE_ASSISTANT_URL ?? '').trim()
export const QUESTIONS_PER_FILE = 15

export const fetchAssistantStatus = async (): Promise<AssistantStatus> => ({ enabled: assistantUrl() !== '', questions_per_session: QUESTIONS_PER_FILE })

export type ModelCall = (prompt: string, schema: Record<string, unknown> | null) => Promise<string>

export const askModel: ModelCall = async (prompt, schema) => {
  const url = assistantUrl()
  if (!url) throw new ApiError('The assistant is not switched on yet.')
  let response: Response
  try {
    response = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt, schema }) })
  } catch {
    throw new ApiError('The assistant could not be reached. Please try again.')
  }
  let body: { text?: string; error?: string } = {}
  try {
    body = await response.json()
  } catch {
    /* not JSON */
  }
  if (!response.ok) throw new ApiError(body.error ?? 'The assistant had a problem. Please try again.', response.status)
  if (typeof body.text !== 'string') throw new ApiError('The assistant gave an answer I could not read. Please try again.')
  return body.text
}

/**
 * A question takes two trips to the model, with this page in charge of both:
 * 1. the model turns the question into a small plan; Python checks the plan against what the data
 *    contains and runs it locally (the model never sees rows and never writes SQL);
 * 2. the model words the answer from the resulting numbers. If that step fails, a plain summary is used.
 */
export async function askQuestion(question: string, engine: Engine = getEngine(), model: ModelCall = askModel): Promise<Answer> {
  const begin = parse<AskPlanRequest>(await engine.call('ask_begin', question))
  const rawPlan = await model(begin.prompt, begin.schema)
  const done = parse<{ description: string; measure: string; rows: Answer['rows']; answer_prompt: string; fallback: string }>(await engine.call('ask_finish', question, rawPlan))
  let answer = done.fallback
  try {
    const worded = (await model(done.answer_prompt, null)).trim()
    if (worded) answer = worded
  } catch {
    /* keep the plain summary */
  }
  return { answer, description: done.description, measure: done.measure, rows: done.rows }
}
