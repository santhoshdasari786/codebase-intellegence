import { useParams } from 'react-router'
import { isIndexing, type Repository } from '../../api/repositories'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { formatDateTime } from '../../components/format'
import { Loading } from '../../components/Loading'
import { PageHeader } from '../../components/PageHeader'
import { BackLink } from './BackLink'
import { DeleteRepository } from './DeleteRepository'
import { JobFailure } from './JobFailure'
import { JobProgress } from './JobProgress'
import { STATES } from './labels'
import { RepositoryTabs } from './RepositoryTabs'
import { SkippedFiles } from './SkippedFiles'
import { UpdateRepository } from './UpdateRepository'
import { useRepository } from './useRepository'
import { VersionSummary } from './VersionSummary'

function Details({ repository }: { repository: Repository }) {
  const { latest_job: job, current } = repository
  const state = STATES[repository.state]
  const failed = job?.status === 'failed' || job?.status === 'cancelled'

  return (
    <>
      <p className="mb-3 text-sm">
        <BackLink />
      </p>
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
      <RepositoryTabs repositoryId={repository.id} />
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
        {current && !failed && !isIndexing(repository) && (
          <UpdateRepository repository={repository} />
        )}
        <DeleteRepository repository={repository} />
      </div>
    </>
  )
}

export function RepositoryOverview() {
  const { repositoryId = '' } = useParams()
  const { query, missing } = useRepository(repositoryId)

  // A failed refresh keeps showing what is already known.
  if (query.data) return <Details repository={query.data} />

  return (
    <>
      <PageHeader title="Repository" />
      {query.isPending ? (
        <Loading />
      ) : missing ? (
        <EmptyState title="That repository does not exist.">
          <BackLink />
        </EmptyState>
      ) : (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      )}
    </>
  )
}
