/// <reference lib="webworker" />
import { PYODIDE_URL, PYTHON_PACKAGES } from './config'
import type { EngineStage, FromWorker, ToWorker } from './protocol'

// Runs inside a Web Worker so loading and crunching never freezes the page.
const send = (message: FromWorker) => self.postMessage(message)
const progress = (stage: EngineStage) => send({ type: 'progress', stage })

interface PyModule {
  [fn: string]: (...args: unknown[]) => unknown
}
interface Pyodide {
  loadPackage(names: string[]): Promise<void>
  FS: { mkdirTree(path: string): void; writeFile(path: string, data: string): void }
  runPython(code: string): unknown
  pyimport(name: string): PyModule
}

let engine: PyModule | null = null

async function boot() {
  progress('python')
  const { loadPyodide } = (await import(/* @vite-ignore */ `${PYODIDE_URL}pyodide.mjs`)) as { loadPyodide(options: { indexURL: string }): Promise<Pyodide> }
  const py = await loadPyodide({ indexURL: PYODIDE_URL })

  progress('packages')
  await py.loadPackage(PYTHON_PACKAGES)

  progress('code')
  const base = new URL('py/', self.location.origin + import.meta.env.BASE_URL).href
  const manifest = (await (await fetch(`${base}manifest.json`, { cache: 'no-cache' })).json()) as { modules: string[]; version: string }
  py.FS.mkdirTree('/home/pyodide/py')
  for (const name of manifest.modules) {
    const response = await fetch(`${base}${name}.py?v=${manifest.version}`)
    if (!response.ok) throw new Error(`Could not load ${name}.py`)
    py.FS.writeFile(`/home/pyodide/py/${name}.py`, await response.text())
  }
  py.runPython("import sys\nsys.path.insert(0, '/home/pyodide/py')")
  engine = py.pyimport('engine')
  progress('ready')
}

const booting = boot().then(
  () => send({ type: 'ready' }),
  (error: unknown) => send({ type: 'failed', message: error instanceof Error ? error.message : String(error) }),
)

self.onmessage = async (event: MessageEvent<ToWorker>) => {
  const msg = event.data
  if (msg.type !== 'call') return
  await booting
  try {
    if (!engine) throw new Error('The analysis engine did not start.')
    // Python gets bytes as a JS Uint8Array; engine.py converts it.
    const value = engine[msg.fn](...msg.args)
    send({ type: 'result', id: msg.id, value: String(value) })
  } catch (error) {
    send({ type: 'error', id: msg.id, message: error instanceof Error ? error.message : String(error) })
  }
}
