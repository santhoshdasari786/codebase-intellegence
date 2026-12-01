import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { getSystemInfo } from '../../api/client'
import { ErrorState } from '../../components/ErrorState'
import { PageHeader } from '../../components/PageHeader'
import { AddRepository } from '../../features/repositories/AddRepository'
import { RepositoryList } from '../../features/repositories/RepositoryList'

export function RepositoriesPage() {
  const [deletedId, setDeletedId] = useState<string | null>(null)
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
      {system.isError && (
        <div className="mb-6">
          <ErrorState error={system.error} onRetry={() => void system.refetch()} />
        </div>
      )}
      {system.data && !system.data.questions_enabled && (
        <div className="mb-6 rounded-xl border border-warning/50 bg-warning-soft px-5 py-4">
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
      <div className="grid items-start gap-8 lg:grid-cols-[22rem_minmax(0,1fr)]">
        <AddRepository limits={system.data?.limits} deletedId={deletedId} />
        <RepositoryList onDeleted={setDeletedId} />
      </div>
    </>
  )
}
