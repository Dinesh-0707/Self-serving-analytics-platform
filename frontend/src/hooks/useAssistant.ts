import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, askQuestion, fetchAssistantStatus } from '../api/client'
import type { Answer } from '../api/types'

export interface Turn {
  id: number
  question: string
  result: { answer: Answer } | { error: string } | null // null while waiting
}

/** Chat state for one cleaned file. Turns live only in this page; nothing is stored. */
export function useAssistant(sessionId: string) {
  const [enabled, setEnabled] = useState<boolean | null>(null)
  const [turns, setTurns] = useState<Turn[]>([])
  const next = useRef(1)
  const busy = turns.some((t) => t.result === null)

  useEffect(() => {
    const ctrl = new AbortController()
    fetchAssistantStatus({ signal: ctrl.signal })
      .then((s) => setEnabled(s.enabled))
      .catch(() => {
        if (!ctrl.signal.aborted) setEnabled(false)
      })
    return () => ctrl.abort()
  }, [])

  const ask = useCallback(
    async (question: string) => {
      const text = question.trim()
      if (!text || busy) return
      const id = next.current++
      setTurns((t) => [...t, { id, question: text, result: null }])
      let result: Turn['result']
      try {
        result = { answer: await askQuestion(sessionId, text) }
      } catch (e) {
        result = { error: e instanceof ApiError ? e.message : 'Something went wrong. Please try again.' }
      }
      setTurns((t) => t.map((x) => (x.id === id ? { ...x, result } : x)))
    },
    [sessionId, busy],
  )

  return { enabled, turns, busy, ask }
}
