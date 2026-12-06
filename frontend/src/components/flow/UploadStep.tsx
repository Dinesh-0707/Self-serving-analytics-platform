import { useRef, useState } from 'react'
import { cn } from '../../lib/cn'
import { Button } from '../ui/Card'

/** Drop zone plus a real file button. The button is the accessible path; drag and drop is a shortcut. */
export function UploadStep({ onFile, error }: { onFile: (file: File) => void; error?: string }) {
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  return (
    <div>
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault()
          setOver(false)
          const f = e.dataTransfer.files[0]
          if (f) onFile(f)
        }}
        className={cn('rounded-xl border border-dashed border-baseline bg-surface px-6 py-12 text-center', over && 'border-series bg-grid')}
      >
        <p className="text-lg font-semibold">Drop a sales file here</p>
        <p className="mx-auto mt-1 max-w-md text-ink-2">A .csv up to 5 MB, with one row per sale. Any column names are fine.</p>
        <Button className="mt-5" onClick={() => input.current?.click()}>
          Choose a file
        </Button>
        <input
          ref={input}
          type="file"
          accept=".csv,text/csv"
          className="sr-only"
          aria-label="Choose a CSV file"
          data-testid="file-input"
          onChange={(e) => {
            const f = e.target.files?.[0]
            if (f) onFile(f)
            e.target.value = ''
          }}
        />
      </div>
      {error && (
        <p role="alert" className="mt-3 text-sm font-medium">
          {error}
        </p>
      )}
      <p className="mt-4 max-w-prose text-sm text-ink-2">Your file is cleaned in memory and kept for 30 minutes so you can download the result, then deleted. Nothing is saved to an account.</p>
    </div>
  )
}
