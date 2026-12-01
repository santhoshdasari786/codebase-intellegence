import { useQuery } from '@tanstack/react-query'
import { useParams, useSearchParams } from 'react-router'
import { listFiles } from '../../api/explorer'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { Loading } from '../../components/Loading'
import { readLines } from '../../components/paths'
import { useReadyRepository } from '../repositories/useReadyRepository'
import { FileTree } from './FileTree'
import { FileView } from './FileView'
import { SymbolSearch } from './SymbolSearch'

export function Explorer() {
  const repository = useReadyRepository()
  const selected = useParams()['*'] ?? ''
  const [search] = useSearchParams()
  const version = repository.current.indexed_at
  const tree = useQuery({
    queryKey: ['files', repository.id, version],
    queryFn: ({ signal }) => listFiles(repository.id, signal),
  })

  if (tree.isError) return <ErrorState error={tree.error} onRetry={() => void tree.refetch()} />
  if (!tree.data) return <Loading />
  const { files } = tree.data
  if (files.length === 0) return <EmptyState title="No files were indexed." />
  const node = files.find((file) => file.path === selected)

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[18rem_minmax(0,1fr)]">
      <div className="min-w-0 rounded-xl border border-line bg-panel p-3">
        <SymbolSearch repositoryId={repository.id} version={version} />
        <FileTree files={files} repositoryId={repository.id} selected={selected} />
        <p className="mt-3 text-xs text-muted">
          Skipped files and why are listed on the Overview tab.
        </p>
      </div>
      <div className="min-w-0">
        {node ? (
          <FileView
            key={node.id}
            repositoryId={repository.id}
            node={node}
            highlight={readLines(search.get('lines'))}
          />
        ) : selected ? (
          <EmptyState title="That file is not in this repository.">
            It may have been skipped, or removed by a later update.
          </EmptyState>
        ) : (
          <EmptyState title="Choose a file to read it." />
        )}
      </div>
    </div>
  )
}
