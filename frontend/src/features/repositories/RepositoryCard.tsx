import { useId } from 'react'
import { Link } from 'react-router'
import type { Repository } from '../../api/repositories'
import { formatDateTime, plural } from '../../components/format'

const STATES: Record<Repository['state'], { label: string; style: string }> = {
  queued: { label: 'Queued', style: 'bg-accent-soft text-ink' },
  indexing: { label: 'Indexing', style: 'bg-accent-soft text-ink' },
  ready: { label: 'Ready', style: 'border border-success text-success' },
  failed: { label: 'Failed', style: 'border border-danger text-danger' },
}

type Stage = NonNullable<NonNullable<Repository['latest_job']>['stage']>

const STAGES: Record<Stage, string> = {
  fetching: 'Downloading',
  extracting: 'Unpacking',
  discovering: 'Finding files',
  analysing: 'Reading code',
  chunking: 'Splitting into pieces',
  embedding: 'Building search data',
  publishing: 'Finishing',
}

function Summary({ repository }: { repository: Repository }) {
  const { state, current, latest_job: job } = repository
  if (current) {
    const languages = Object.entries(current.languages)
      .sort(([, a], [, b]) => b - a)
      .map(([language, count]) => `${language} ${count}`)
      .join(', ')
    return (
      <p>
        {plural(current.files_indexed, 'file')} indexed
        {languages && ` · ${languages}`} · {formatDateTime(current.indexed_at)} · version{' '}
        <code>{current.revision.slice(0, 7)}</code>
      </p>
    )
  }
  if (state === 'failed' && job?.error) return <p className="text-danger">{job.error.message}</p>
  if (state === 'indexing' && job?.stage) return <p>{STAGES[job.stage]}</p>
  if (state === 'queued') return <p>Waiting to be indexed.</p>
  return null
}

export function RepositoryCard({
  repository,
  onDelete,
}: {
  repository: Repository
  onDelete: (trigger: HTMLButtonElement) => void
}) {
  const id = useId()
  const state = STATES[repository.state]

  return (
    <li aria-labelledby={id} className="rounded-xl border border-line bg-panel p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 id={id} className="font-semibold break-words">
            <Link to={`/repositories/${repository.id}`} className="hover:underline">
              {repository.name}
            </Link>
          </h3>
          <p className="mt-0.5 text-xs text-muted">
            {repository.source_type === 'github' ? 'GitHub' : 'ZIP upload'} · added{' '}
            {formatDateTime(repository.created_at)}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${state.style}`}>
            {state.label}
          </span>
          <button
            type="button"
            aria-label={`Delete ${repository.name}`}
            onClick={(event) => {
              onDelete(event.currentTarget)
            }}
            className="rounded-md px-2 py-1 text-sm text-muted hover:bg-accent-soft hover:text-danger"
          >
            Delete
          </button>
        </div>
      </div>
      <div className="mt-2 text-sm break-words text-muted">
        <Summary repository={repository} />
      </div>
    </li>
  )
}
