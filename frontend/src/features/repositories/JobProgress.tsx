import { useId } from 'react'
import type { Repository } from '../../api/repositories'
import { PIPELINE, STAGES } from './labels'

type Job = NonNullable<Repository['latest_job']>

export function JobProgress({ job }: { job: Job }) {
  const id = useId()
  const current = job.stage === null ? -1 : PIPELINE.indexOf(job.stage)
  const stage = job.status === 'queued' || job.stage === null ? null : STAGES[job.stage]
  // Search data is built piece by piece; the other stages count files.
  const unit = job.stage === 'embedding' ? 'pieces' : 'files'

  return (
    <section aria-labelledby={id} className="rounded-xl border border-line bg-panel p-5">
      <h2 id={id} className="text-lg font-semibold">
        Progress
      </h2>
      {/* Only the stage is announced; counts would interrupt a screen reader all the time. */}
      <p role="status" className="mt-1 text-sm text-muted">
        {stage === null ? 'Waiting for its turn.' : `Now: ${stage}.`}
      </p>
      <ol className="mt-4 space-y-2">
        {PIPELINE.map((name, index) => {
          const state = index < current ? 'Done' : index === current ? 'In progress' : 'Waiting'
          return (
            <li
              key={name}
              aria-label={`${STAGES[name]}: ${state}`}
              aria-current={index === current ? 'step' : undefined}
              className="flex items-center justify-between gap-3 rounded-md px-3 py-2 text-sm aria-[current=step]:bg-accent-soft"
            >
              <span className={index > current ? 'text-muted' : 'font-medium'}>{STAGES[name]}</span>
              <span className="text-muted">{state}</span>
            </li>
          )
        })}
      </ol>
      {job.status === 'running' && job.progress_total > 0 && (
        <div className="mt-3">
          <progress
            value={job.progress_done}
            max={job.progress_total}
            aria-label={`Processed ${unit}`}
            className="h-2 w-full accent-accent"
          />
          <p className="mt-1 text-sm text-muted">
            {job.progress_done.toLocaleString('en')} of {job.progress_total.toLocaleString('en')}{' '}
            {unit}
          </p>
        </div>
      )}
    </section>
  )
}
