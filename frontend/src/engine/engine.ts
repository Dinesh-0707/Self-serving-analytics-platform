import { ApiError } from '../api/errors'
import type { EngineFn, EngineStage, FromWorker, ToWorker } from './protocol'

/** What the rest of the app needs from the Python engine. Tests replace it with a fake. */
export interface Engine {
  /** Start loading (if not started) and resolve when Python is ready. */
  ready(onStage?: (stage: EngineStage) => void): Promise<void>
  call(fn: EngineFn, ...args: (string | Uint8Array)[]): Promise<string>
}

export const STAGE_TEXT: Record<EngineStage, string> = {
  python: 'Starting Python in your browser...',
  packages: 'Loading pandas...',
  code: 'Loading the cleaning code...',
  ready: 'Ready',
}

/** The real engine: a Web Worker running Pyodide. Created on first use, kept for the life of the tab. */
export class WorkerEngine implements Engine {
  private worker: Worker | null = null
  private nextId = 1
  private pending = new Map<number, { resolve: (v: string) => void; reject: (e: Error) => void }>()
  private stage: EngineStage | null = null
  private listeners = new Set<(s: EngineStage) => void>()
  private readyPromise: Promise<void> | null = null

  private start() {
    if (this.readyPromise) return this.readyPromise
    const worker = new Worker(new URL('./worker.ts', import.meta.url), { type: 'module' })
    this.worker = worker
    this.readyPromise = new Promise<void>((resolve, reject) => {
      worker.onmessage = (event: MessageEvent<FromWorker>) => {
        const m = event.data
        if (m.type === 'progress') {
          this.stage = m.stage
          this.listeners.forEach((l) => l(m.stage))
        } else if (m.type === 'ready') resolve()
        else if (m.type === 'failed') {
          this.readyPromise = null // allow another attempt
          worker.terminate()
          this.worker = null
          reject(new ApiError(`The analysis engine could not start: ${m.message}`))
        } else if (m.type === 'result') this.settle(m.id)?.resolve(m.value)
        else if (m.type === 'error') this.settle(m.id)?.reject(new ApiError(m.message))
      }
      worker.onerror = () => {
        this.readyPromise = null
        reject(new ApiError('The analysis engine crashed. Please reload the page.'))
      }
    })
    return this.readyPromise
  }

  private settle(id: number) {
    const entry = this.pending.get(id)
    this.pending.delete(id)
    return entry
  }

  async ready(onStage?: (stage: EngineStage) => void) {
    if (onStage) {
      this.listeners.add(onStage)
      if (this.stage) onStage(this.stage)
    }
    try {
      await this.start()
    } finally {
      if (onStage) this.listeners.delete(onStage)
    }
  }

  async call(fn: EngineFn, ...args: (string | Uint8Array)[]) {
    await this.start()
    const worker = this.worker
    if (!worker) throw new ApiError('The analysis engine is not running. Please reload the page.')
    const id = this.nextId++
    const message: ToWorker = { type: 'call', id, fn, args }
    return new Promise<string>((resolve, reject) => {
      this.pending.set(id, { resolve, reject })
      worker.postMessage(message)
    })
  }
}

let current: Engine = new WorkerEngine()
export const getEngine = () => current
/** For tests. */
export function setEngine(engine: Engine) {
  current = engine
}
