import { ApiError } from '../api/errors'
import type { Engine } from '../engine/engine'
import type { EngineFn, EngineStage } from '../engine/protocol'

type Handler = (...args: (string | Uint8Array)[]) => string | Promise<string>

/** A stand-in for the Python engine: each function answers with a prepared JSON string. */
export class FakeEngine implements Engine {
  calls: { fn: EngineFn; args: (string | Uint8Array)[] }[] = []
  stages: EngineStage[] = ['python', 'packages', 'code', 'ready']
  failToStart: string | null = null
  private handlers: Partial<Record<EngineFn, Handler>>
  constructor(handlers: Partial<Record<EngineFn, Handler>> = {}) {
    this.handlers = handlers
  }

  async ready(onStage?: (s: EngineStage) => void) {
    if (this.failToStart) throw new ApiError(this.failToStart)
    this.stages.forEach((s) => onStage?.(s))
  }

  async call(fn: EngineFn, ...args: (string | Uint8Array)[]) {
    this.calls.push({ fn, args })
    const handler = this.handlers[fn]
    if (!handler) return JSON.stringify({ error: `no handler for ${fn}` })
    return handler(...args)
  }

  callsTo(fn: EngineFn) {
    return this.calls.filter((c) => c.fn === fn)
  }
}
