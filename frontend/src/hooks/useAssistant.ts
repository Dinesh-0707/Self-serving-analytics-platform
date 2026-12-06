import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, askQuestion, fetchAssistantStatus } from '../api/client'
import type { Answer } from '../api/types'

export interface Turn {
  id: number
  question: string
  result: { answer: Answer } | { error: string } | null // null while waiting
}

/** Chat state for one cleaned file. Turns live only in this page; nothing is stored. */
export function useAssistant() {
  const [status, setStatus] = useState<{ enabled: boolean; limit: number } | null>(null)
  const [turns, setTurns] = useState<Turn[]>([])
  const next = useRef(1)
  const busy = turns.some((t) => t.result === null)

  useEffect(() => {
    void fetchAssistantStatus().then((s) => setStatus({ enabled: s.enabled, limit: s.questions_per_session }))
  }, [])

  const used = turns.length
  const ask = useCallback(
    async (question: string) => {
      const text = question.trim()
      if (!text || busy || !status) return
      if (used >= status.limit) return
      const id = next.current++
      setTurns((t) => [...t, { id, question: text, result: null }])
      let result: Turn['result']
      try {
        result = { answer: await askQuestion(text) }
      } catch (e) {
        result = { error: e instanceof ApiError ? e.message : 'Something went wrong. Please try again.' }
      }
      setTurns((t) => t.map((x) => (x.id === id ? { ...x, result } : x)))
    },
    [busy, status, used],
  )

  return { enabled: status === null ? null : status.enabled, limit: status?.limit ?? 0, used, turns, busy, ask }
}
