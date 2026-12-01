import { useId } from 'react'
import { Link } from 'react-router'
import { isIndexing, type Repository } from '../../api/repositories'
import { formatDateTime, plural } from '../../components/format'
import { languageList, STAGES, STATES } from './labels'

function Summary({ repository }: { repository: Repository }) {
  const { state, current, latest_job: job } = repository
  if (current) {
    const languages = languageList(current.languages)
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

/** A later run of a repository that already has a version in use. */
function UpdateNote({ repository }: { repository: Repository }) {
  const { current, latest_job: job } = repository
  if (!current || !job) return null
  if (isIndexing(repository)) {
    return <p>An update is being indexed. The earlier version is in use.</p>
  }
  if (job.status !== 'failed') return null
  return <p className="text-warning">The last update failed. The earlier version is in use.</p>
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
        <UpdateNote repository={repository} />
      </div>
    </li>
  )
}
