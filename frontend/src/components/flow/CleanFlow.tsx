import { useCleanFlow } from '../../hooks/useCleanFlow'
import { STAGE_TEXT } from '../../engine/engine'
import { ResultStep } from './ResultStep'
import { ReviewStep } from './ReviewStep'
import { UploadStep } from './UploadStep'

export function CleanFlow() {
  const { state, choose, setRole, toggleRule, clean, reset } = useCleanFlow()
  switch (state.step) {
    case 'choose':
      return <UploadStep onFile={choose} error={state.error} />
    case 'reading':
      return (
        <p role="status" className="text-ink-2">
          {state.stage && state.stage !== 'ready' ? `${STAGE_TEXT[state.stage]} The first visit downloads about 30 MB, then it is cached.` : `Reading ${state.file.name}...`}
        </p>
      )
    case 'review':
      return <ReviewStep profile={state.profile} overrides={state.overrides} confirmed={state.confirmed} refreshing={state.refreshing} error={state.error} fileName={state.file.name} onRole={setRole} onToggle={toggleRule} onClean={clean} onBack={reset} />
    case 'cleaning':
      return (
        <p role="status" className="text-ink-2">
          Cleaning {state.file.name}...
        </p>
      )
    case 'done':
      return <ResultStep result={state.result} dashboard={state.dashboard} dashboardError={state.dashboardError} onReset={reset} />
  }
}
