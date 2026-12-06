import { useState, type FormEvent } from 'react'
import { useAssistant } from '../../hooks/useAssistant'
import { DataTable } from '../DataTable'
import { Button, Card } from '../ui/Card'

const SUGGESTIONS = ['What are my best sellers?', 'How did sales change month by month?', 'Which day of the week is busiest?']

export function AskPanel() {
  const { enabled, limit, used, turns, busy, ask } = useAssistant()
  const [text, setText] = useState('')

  if (enabled === null) return null
  if (!enabled) {
    return (
      <Card>
        <h2 className="text-base font-semibold">Ask a question</h2>
        <p className="mt-1 max-w-prose text-[15px] text-ink-2">The assistant is not switched on for this site yet. Everything else works without it.</p>
      </Card>
    )
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const q = text
    setText('')
    void ask(q)
  }

  return (
    <Card aria-label="Ask a question">
      <h2 className="text-base font-semibold">Ask a question about your sales</h2>
      <p className="mt-1 max-w-prose text-sm text-ink-2">Answers are worked out on your device from your cleaned data. Only your question and the column names are sent to Gemini, never your rows. Each answer shows the numbers behind it.</p>

      <ul className="mt-4 space-y-5" aria-live="polite">
        {turns.map((t) => (
          <li key={t.id}>
            <p className="font-medium">{t.question}</p>
            {t.result === null && (
              <p role="status" className="mt-1 text-sm text-ink-2">
                Working it out...
              </p>
            )}
            {t.result && 'error' in t.result && (
              <p role="alert" className="mt-1 text-[15px]">
                {t.result.error}
              </p>
            )}
            {t.result && 'answer' in t.result && (
              <div className="mt-1">
                <p className="max-w-prose text-[15px] leading-relaxed">{t.result.answer.answer}</p>
                <details className="mt-2 text-sm">
                  <summary className="cursor-pointer text-ink-2 hover:text-ink">Show the numbers</summary>
                  <p className="mt-2 text-ink-2">Calculated: {t.result.answer.description}</p>
                  {t.result.answer.rows.length > 1 && (
                    <div className="mt-2">
                      <DataTable rows={t.result.answer.rows.map((r) => ({ label: r.label, value: r.value ?? 0 }))} labelHeader="Group" valueHeader={t.result.answer.measure} />
                    </div>
                  )}
                </details>
              </div>
            )}
          </li>
        ))}
      </ul>

      {turns.length === 0 && (
        <div className="mt-4 flex flex-wrap gap-2">
          {SUGGESTIONS.map((q) => (
            <Button key={q} onClick={() => void ask(q)} disabled={busy}>
              {q}
            </Button>
          ))}
        </div>
      )}

      {used >= limit && <p className="mt-4 text-sm text-ink-2">That is all {limit} questions for this file. Clean it again to ask more.</p>}

      <form onSubmit={submit} className="mt-4 flex gap-2">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={500}
          aria-label="Your question"
          placeholder="For example: how much did we make from cash sales in March?"
          className="h-10 min-w-0 flex-1 rounded-lg border border-line bg-surface px-3 text-ink placeholder:text-ink-2"
        />
        <Button type="submit" disabled={busy || !text.trim() || used >= limit} className="h-10 border-transparent bg-series text-white hover:bg-series hover:opacity-90">
          Ask
        </Button>
      </form>
    </Card>
  )
}
