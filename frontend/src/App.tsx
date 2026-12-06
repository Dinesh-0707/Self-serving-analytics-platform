import { useEffect, useState } from 'react'
import { waitForEngine } from './api/client'
import { Dashboard } from './components/Dashboard'
import { CleanFlow } from './components/flow/CleanFlow'
import { Button } from './components/ui/Card'
import { cn } from './lib/cn'
import { useDemo } from './hooks/useDemo'

function Skeleton() {
  return (
    <div className="space-y-4" aria-hidden>
      <div className="h-40 animate-pulse rounded-xl bg-grid" />
      <div className="h-64 animate-pulse rounded-xl bg-grid" />
    </div>
  )
}

function Demo() {
  const { state, retry } = useDemo()
  return (
    <>
      <p className="mb-5 max-w-prose text-ink-2">A cafe's messy sales file, cleaned automatically and summarised. Switch to Your data to try your own file; it is processed on your device and never uploaded.</p>
      {state.status === 'loading' && (
        <>
          <p role="status" className="mb-4 text-sm text-ink-2">
            Loading the demo...
          </p>
          <Skeleton />
        </>
      )}
      {state.status === 'error' && (
        <div role="alert" className="rounded-xl border border-line bg-surface p-5">
          <p className="font-semibold">The demo could not load</p>
          <p className="mt-1 text-ink-2">{state.message}</p>
          <Button className="mt-4" onClick={retry}>
            Try again
          </Button>
        </div>
      )}
      {state.status === 'ready' && <Dashboard data={state.data} />}
    </>
  )
}

type Tab = 'demo' | 'yours'

export default function App() {
  const [tab, setTab] = useState<Tab>('demo')
  // Start downloading Python as soon as the person opens the upload tab, so it is ready by the time a file is chosen.
  useEffect(() => {
    if (tab === 'yours') waitForEngine().catch(() => undefined)
  }, [tab])
  return (
    <div className="mx-auto max-w-6xl px-4 pb-16 pt-8 sm:px-6">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-2xl font-bold tracking-tight">Sales dashboard</h1>
        <nav aria-label="Sections" className="flex rounded-lg border border-line p-0.5 text-sm">
          {([['demo', 'Demo'], ['yours', 'Your data']] as const).map(([id, label]) => (
            <button key={id} type="button" aria-current={tab === id ? 'page' : undefined} onClick={() => setTab(id)} className={cn('rounded-md px-3 py-1.5', tab === id ? 'bg-grid font-medium text-ink' : 'text-ink-2 hover:text-ink')}>
              {label}
            </button>
          ))}
        </nav>
      </header>
      <main>
        {/* Both stay mounted so switching tabs never loses a half-finished upload or reloads the demo. */}
        <div hidden={tab !== 'demo'}>
          <Demo />
        </div>
        <div hidden={tab !== 'yours'}>
          <CleanFlow />
        </div>
      </main>
    </div>
  )
}
