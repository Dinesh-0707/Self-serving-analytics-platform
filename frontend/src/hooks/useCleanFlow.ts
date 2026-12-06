import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, checkFile, fetchCleanDashboard, fetchProfile, runClean, waitForEngine } from '../api/client'
import type { CleanResult, Dashboard, Profile } from '../api/types'
import type { EngineStage } from '../engine/protocol'

export type FlowState =
  | { step: 'choose'; error?: string }
  | { step: 'reading'; file: File; stage: EngineStage | null }
  | { step: 'review'; file: File; profile: Profile; overrides: Record<string, string>; confirmed: string[]; refreshing: boolean; error?: string }
  | { step: 'cleaning'; file: File }
  | { step: 'done'; file: File; result: CleanResult; dashboard: Dashboard | null; dashboardError?: string }

const messageOf = (e: unknown) => (e instanceof ApiError ? e.message : 'Something went wrong. Please try again.')

/**
 * The Clean flow: choose a file, review what was detected, confirm rules, clean, then see the dashboard.
 * Everything runs in the browser. `epoch` guards against a slow step finishing after the person moved on.
 */
export function useCleanFlow() {
  const [state, setState] = useState<FlowState>({ step: 'choose' })
  const epoch = useRef(0)
  // Handlers read the latest state from here, so they never depend on a deferred state updater.
  const stateRef = useRef(state)
  useEffect(() => {
    stateRef.current = state
  })
  useEffect(() => () => void epoch.current++, [])

  const begin = () => ++epoch.current
  const current = (n: number) => n === epoch.current

  const choose = useCallback(async (file: File) => {
    const problem = checkFile(file)
    if (problem) return setState({ step: 'choose', error: problem })
    const run = begin()
    setState({ step: 'reading', file, stage: null })
    try {
      await waitForEngine((stage) => current(run) && setState((s) => (s.step === 'reading' ? { ...s, stage } : s)))
      const profile = await fetchProfile({ file })
      if (current(run)) setState({ step: 'review', file, profile, overrides: {}, confirmed: [], refreshing: false })
    } catch (e) {
      if (current(run)) setState({ step: 'choose', error: messageOf(e) })
    }
  }, [])

  const setRole = useCallback(async (column: string, role: string) => {
    const now = stateRef.current
    if (now.step !== 'review') return
    const overrides = { ...now.overrides, [column]: role }
    setState({ ...now, overrides, refreshing: true, error: undefined })
    const run = begin()
    try {
      const profile = await fetchProfile({ file: now.file, roleOverrides: overrides })
      // keep only confirmations that still exist after the roles changed
      if (current(run)) setState((s) => (s.step === 'review' ? { ...s, profile, refreshing: false, confirmed: s.confirmed.filter((id) => profile.suggested_rules.some((r) => r.id === id)) } : s))
    } catch (e) {
      if (current(run)) setState((s) => (s.step === 'review' ? { ...s, refreshing: false, error: messageOf(e) } : s))
    }
  }, [])

  const toggleRule = useCallback((id: string) => {
    setState((s) => (s.step === 'review' ? { ...s, confirmed: s.confirmed.includes(id) ? s.confirmed.filter((x) => x !== id) : [...s.confirmed, id] } : s))
  }, [])

  const clean = useCallback(async () => {
    const now = stateRef.current
    if (now.step !== 'review') return
    const { file, overrides, confirmed, profile } = now
    const run = begin()
    setState({ step: 'cleaning', file })
    try {
      const result = await runClean({ file, roleOverrides: overrides, confirmedRules: confirmed })
      if (!current(run)) return
      setState({ step: 'done', file, result, dashboard: null })
      try {
        const dashboard = await fetchCleanDashboard()
        if (current(run)) setState((s) => (s.step === 'done' ? { ...s, dashboard } : s))
      } catch (e) {
        if (current(run)) setState((s) => (s.step === 'done' ? { ...s, dashboardError: messageOf(e) } : s))
      }
    } catch (e) {
      if (current(run)) setState({ step: 'review', file, profile, overrides, confirmed, refreshing: false, error: messageOf(e) })
    }
  }, [])

  const reset = useCallback(() => {
    begin()
    setState({ step: 'choose' })
  }, [])

  return { state, choose, setRole, toggleRule, clean, reset }
}
