/** Messages between the page and the Web Worker that runs Python. */

/** Python functions the page may call. Each takes and returns plain strings (JSON), except file bytes. */
export type EngineFn = 'profile' | 'clean' | 'get_file' | 'build_dashboard' | 'ask_begin' | 'ask_finish' | 'reset'

export type EngineStage = 'python' | 'packages' | 'code' | 'ready'

export type ToWorker = { type: 'call'; id: number; fn: EngineFn; args: (string | Uint8Array)[] }

export type FromWorker =
  | { type: 'progress'; stage: EngineStage }
  | { type: 'ready' }
  | { type: 'failed'; message: string }
  | { type: 'result'; id: number; value: string }
  | { type: 'error'; id: number; message: string }
