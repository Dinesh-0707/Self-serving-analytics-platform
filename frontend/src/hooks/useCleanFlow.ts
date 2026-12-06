import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, checkFile, fetchCleanDashboard, fetchProfile, runClean, waitForServer } from '../api/client'
import type { CleanResult, Dashboard, Profile } from '../api/types'

export type FlowState =
  | { step: 'choose'; error?: string }
  | { step: 'reading'; file: File; slow: boolean }
  | { step: 'review'; file: File; profile: Profile; overrides: Record<string, string>; confirmed: string[]; refreshing: boolean; error?: string }
  | { step: 'cleaning'; file: File }
  | { step: 'done'; file: File; result: CleanResult; dashboard: Dashboard | null; dashboardError?: string }

const messageOf = (e: unknown) => (e instanceof ApiError ? e.message : 'Something went wrong. Please try again.')

/** The Clean flow: choose a file, review what was detected, confirm rules, clean, then see the dashboard. */
export function useCleanFlow() {
  const [state, setState] = useState<FlowState>({ step: 'choose' })
  const abort = useRef<AbortController | null>(null)
  // Handlers read the latest state from here, so they never depend on a deferred state updater.
  const stateRef = useRef(state)
  useEffect(() => {
    stateRef.current = state
  })

  const fresh = () => {
    abort.current?.abort()
    abort.current = new AbortController()
    return abort.current.signal
  }
  useEffect(() => () => abort.current?.abort(), [])

  const choose = useCallback(async (file: File) => {
    const problem = checkFile(file)
    if (problem) return setState({ step: 'choose', error: problem })
    const signal = fresh()
    setState({ step: 'reading', file, slow: false })
    try {
      await waitForServer({ signal, onSlow: () => setState((s) => (s.step === 'reading' ? { ...s, slow: true } : s)) })
      const profile = await fetchProfile({ file }, { signal })
      setState({ step: 'review', file, profile, overrides: {}, confirmed: [], refreshing: false })
    } catch (e) {
      if (!signal.aborted) setState({ step: 'choose', error: messageOf(e) })
    }
  }, [])

  const setRole = useCallback(async (column: string, role: string) => {
    const current = stateRef.current
    if (current.step !== 'review') return
    const { file } = current
    const overrides = { ...current.overrides, [column]: role }
    setState({ ...current, overrides, refreshing: true, error: undefined })
    const signal = fresh()
    try {
      const profile = await fetchProfile({ file, roleOverrides: overrides }, { signal })
      // keep only confirmations that still exist after the roles changed
      setState((s) => (s.step === 'review' ? { ...s, profile, refreshing: false, confirmed: s.confirmed.filter((id) => profile.suggested_rules.some((r) => r.id === id)) } : s))
    } catch (e) {
      if (!signal.aborted) setState((s) => (s.step === 'review' ? { ...s, refreshing: false, error: messageOf(e) } : s))
    }
  }, [])

  const toggleRule = useCallback((id: string) => {
    setState((s) => (s.step === 'review' ? { ...s, confirmed: s.confirmed.includes(id) ? s.confirmed.filter((x) => x !== id) : [...s.confirmed, id] } : s))
  }, [])

  const clean = useCallback(async () => {
    if (state.step !== 'review') return
    const { file, overrides, confirmed, profile } = state
    const signal = fresh()
    setState({ step: 'cleaning', file })
    try {
      const result = await runClean({ file, roleOverrides: overrides, confirmedRules: confirmed }, { signal })
      setState({ step: 'done', file, result, dashboard: null })
      try {
        const dashboard = await fetchCleanDashboard(result.session_id, { signal })
        setState((s) => (s.step === 'done' ? { ...s, dashboard } : s))
      } catch (e) {
        if (!signal.aborted) setState((s) => (s.step === 'done' ? { ...s, dashboardError: messageOf(e) } : s))
      }
    } catch (e) {
      if (!signal.aborted) setState({ step: 'review', file, profile, overrides, confirmed, refreshing: false, error: messageOf(e) })
    }
  }, [state])

  const reset = useCallback(() => {
    abort.current?.abort()
    setState({ step: 'choose' })
  }, [])

  return { state, choose, setRole, toggleRule, clean, reset }
}
