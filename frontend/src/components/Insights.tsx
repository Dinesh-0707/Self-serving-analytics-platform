import { Card } from './ui/Card'

export function Insights({ insights, notes }: { insights: string[]; notes: string[] }) {
  if (!insights.length && !notes.length) return null
  return (
    <Card className="arrive" aria-label="What stands out">
      <h2 className="text-base font-semibold">What stands out</h2>
      <ul className="mt-3 grid gap-x-8 gap-y-2 text-[15px] leading-relaxed md:grid-cols-2">
        {insights.map((t) => (
          <li key={t}>
            {t}
          </li>
        ))}
      </ul>
      {notes.length > 0 && (
        <ul className="mt-4 space-y-1 border-t border-grid pt-3 text-sm text-ink-2">
          {notes.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      )}
    </Card>
  )
}
