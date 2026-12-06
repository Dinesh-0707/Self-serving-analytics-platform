import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, fetchDemo, waitForServer } from '../api/client'
import type { Dashboard } from '../api/types'

export type DemoState =
  | { status: 'loading'; slow: boolean }
  | { status: 'ready'; data: Dashboard }
  | { status: 'error'; message: string }

/** Load the demo dashboard. Wakes a sleeping server first and says so if it is slow. */
export function useDemo() {
  const [state, setState] = useState<DemoState>({ status: 'loading', slow: false })
  const [attempt, setAttempt] = useState(0)
  const controller = useRef<AbortController | null>(null)

  useEffect(() => {
    const ctrl = new AbortController()
    controller.current = ctrl
    ;(async () => {
      try {
        await waitForServer({ signal: ctrl.signal, onSlow: () => setState((s) => (s.status === 'loading' ? { status: 'loading', slow: true } : s)) })
        const data = await fetchDemo({ signal: ctrl.signal })
        setState({ status: 'ready', data })
      } catch (error) {
        if (ctrl.signal.aborted) return
        setState({ status: 'error', message: error instanceof ApiError ? error.message : 'Something went wrong.' })
      }
    })()
    return () => ctrl.abort()
  }, [attempt])

  const retry = useCallback(() => {
    setState({ status: 'loading', slow: false })
    setAttempt((n) => n + 1)
  }, [])
  return { state, retry }
}
