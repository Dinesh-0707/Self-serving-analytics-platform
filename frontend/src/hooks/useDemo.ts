import { useCallback, useEffect, useState } from 'react'
import { ApiError, fetchDemo } from '../api/client'
import type { Dashboard } from '../api/types'

export type DemoState = { status: 'loading' } | { status: 'ready'; data: Dashboard } | { status: 'error'; message: string }

/** The demo is a pre-built dashboard file, so there is no server to wake and no Python to load. */
export function useDemo() {
  const [state, setState] = useState<DemoState>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const ctrl = new AbortController()
    fetchDemo(ctrl.signal).then(
      (data) => setState({ status: 'ready', data }),
      (error: unknown) => {
        if (!ctrl.signal.aborted) setState({ status: 'error', message: error instanceof ApiError ? error.message : 'Something went wrong.' })
      },
    )
    return () => ctrl.abort()
  }, [attempt])

  const retry = useCallback(() => {
    setState({ status: 'loading' })
    setAttempt((n) => n + 1)
  }, [])
  return { state, retry }
}
