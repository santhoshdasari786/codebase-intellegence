import { useQuery } from '@tanstack/react-query'
import { getSystemInfo } from '../../api/client'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { Loading } from '../../components/Loading'
import { PageHeader } from '../../components/PageHeader'

export function RepositoriesPage() {
  const system = useQuery({
    queryKey: ['system'],
    queryFn: ({ signal }) => getSystemInfo(signal),
  })

  return (
    <>
      <PageHeader
        title="Repositories"
        description="Ask questions about a codebase and see the files and lines behind each answer."
      />
      {system.isPending ? (
        <Loading />
      ) : system.isError ? (
        <ErrorState error={system.error} onRetry={() => void system.refetch()} />
      ) : (
        <div className="space-y-6">
          {!system.data.questions_enabled && (
            <div className="rounded-xl border border-warning/50 bg-warning-soft px-5 py-4">
              <p className="font-medium">Questions are turned off until these settings are set:</p>
              <ul className="mt-2 flex flex-wrap gap-2">
                {system.data.missing_settings.map((name) => (
                  <li key={name}>
                    <code className="rounded bg-panel px-2 py-0.5 text-sm break-all">{name}</code>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <EmptyState title="No repositories yet">Adding repositories is not built yet.</EmptyState>
        </div>
      )}
    </>
  )
}
