import { Outlet, useParams } from 'react-router'
import { isIndexing, type Repository } from '../../api/repositories'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { Loading } from '../../components/Loading'
import { PageHeader } from '../../components/PageHeader'
import { BackLink } from './BackLink'
import { RepositoryTabs } from './RepositoryTabs'
import { useRepository } from './useRepository'

/** A repository that has a published version to look at. */
export type ReadyRepository = Repository & { current: NonNullable<Repository['current']> }

function isReady(repository: Repository): repository is ReadyRepository {
  return repository.current !== null
}

/** The frame around a repository's screens. They are shown only once it is indexed. */
export function RepositoryShell() {
  const { repositoryId = '' } = useParams()
  const { query, missing } = useRepository(repositoryId)
  const repository = query.data

  if (!repository) {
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

  return (
    <>
      <p className="mb-3 text-sm">
        <BackLink />
      </p>
      <h1 className="mb-3 text-2xl font-semibold tracking-tight break-words">{repository.name}</h1>
      <RepositoryTabs repositoryId={repository.id} />
      {isReady(repository) ? (
        <>
          {isIndexing(repository) && (
            <p className="mb-4 rounded-md bg-accent-soft px-4 py-2 text-sm">
              An update is being indexed. Until it finishes, the earlier version is used.
            </p>
          )}
          <Outlet context={repository} />
        </>
      ) : (
        <EmptyState title="This repository is not ready yet.">
          Its progress is on the Overview tab.
        </EmptyState>
      )}
    </>
  )
}
