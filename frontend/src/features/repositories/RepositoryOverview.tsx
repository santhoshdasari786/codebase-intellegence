import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { ApiError } from '../../api/client'
import { getRepository, isIndexing, type Repository } from '../../api/repositories'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { formatDateTime } from '../../components/format'
import { Loading } from '../../components/Loading'
import { PageHeader } from '../../components/PageHeader'
import { JobFailure } from './JobFailure'
import { JobProgress } from './JobProgress'
import { POLL_MILLISECONDS, STATES } from './labels'
import { SkippedFiles } from './SkippedFiles'
import { VersionSummary } from './VersionSummary'

const backLink = (
  <Link to="/" className="text-accent underline underline-offset-2">
    Back to repositories
  </Link>
)

function Details({ repository }: { repository: Repository }) {
  const { latest_job: job, current } = repository
  const state = STATES[repository.state]
  const failed = job?.status === 'failed' || job?.status === 'cancelled'

  return (
    <>
      <p className="mb-3 text-sm">{backLink}</p>
      <PageHeader title={repository.name} />
      <div className="-mt-6 mb-6 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${state.style}`}>
          {state.label}
        </span>
        {repository.source_url ? (
          <a
            href={repository.source_url}
            rel="noreferrer"
            target="_blank"
            className="break-all underline underline-offset-2"
          >
            {repository.source_url}
          </a>
        ) : (
          <span>ZIP upload</span>
        )}
        <span>Added {formatDateTime(repository.created_at)}</span>
      </div>
      <div className="space-y-6">
        {job && isIndexing(repository) && <JobProgress job={job} />}
        {failed && <JobFailure repository={repository} />}
        {current && (
          <>
            <VersionSummary version={current} />
            <SkippedFiles
              repositoryId={repository.id}
              version={current.indexed_at}
              counts={current.skipped}
            />
          </>
        )}
      </div>
    </>
  )
}

export function RepositoryOverview() {
  const { repositoryId = '' } = useParams()
  const query = useQuery({
    queryKey: ['repository', repositoryId],
    queryFn: ({ signal }) => getRepository(repositoryId, signal),
    refetchInterval: ({ state }) =>
      state.data && isIndexing(state.data) ? POLL_MILLISECONDS : false,
  })

  // A failed refresh keeps showing what is already known.
  if (query.data) return <Details repository={query.data} />

  const missing =
    query.error instanceof ApiError &&
    (query.error.code === 'not_found' || query.error.code === 'invalid_request')

  return (
    <>
      <PageHeader title="Repository" />
      {query.isPending ? (
        <Loading />
      ) : missing ? (
        <EmptyState title="That repository does not exist.">{backLink}</EmptyState>
      ) : (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      )}
    </>
  )
}
