import { useQuery } from '@tanstack/react-query'
import { useId } from 'react'
import { useSearchParams } from 'react-router'
import { getRelationships, listFiles } from '../../api/explorer'
import { ErrorState } from '../../components/ErrorState'
import { Loading } from '../../components/Loading'
import { Panel } from '../../components/Panel'
import { textInput } from '../../components/styles'
import { ImportList } from './ImportList'

export function FileImports({ repositoryId, version }: { repositoryId: string; version: string }) {
  const id = useId()
  const [search, setSearch] = useSearchParams()
  const fileId = search.get('file') ?? ''
  const tree = useQuery({
    queryKey: ['files', repositoryId, version],
    queryFn: ({ signal }) => listFiles(repositoryId, signal),
  })
  const found = useQuery({
    queryKey: ['relationships', repositoryId, fileId],
    queryFn: ({ signal }) => getRelationships(repositoryId, fileId, signal),
    enabled: fileId !== '',
  })
  const error = tree.error ?? found.error

  return (
    <Panel title="Imports by file">
      <label htmlFor={id} className="mb-1 block text-sm font-medium">
        File
      </label>
      <select
        id={id}
        value={fileId}
        onChange={(event) => {
          setSearch(event.target.value ? { file: event.target.value } : {}, { replace: true })
        }}
        className={`${textInput} max-w-xl`}
      >
        <option value="">Choose a file</option>
        {tree.data?.files.map((file) => (
          <option key={file.id} value={file.id}>
            {file.path}
          </option>
        ))}
      </select>
      <div className="mt-4">
        {error ? (
          <ErrorState
            error={error}
            onRetry={() => void (tree.isError ? tree.refetch() : found.refetch())}
          />
        ) : fileId === '' ? (
          <p className="text-sm text-muted">
            Choose a file to see what it imports and what imports it.
          </p>
        ) : !found.data ? (
          <Loading />
        ) : (
          <div className="grid gap-6 md:grid-cols-2">
            <ImportList
              repositoryId={repositoryId}
              title="Imports"
              items={found.data.imports}
              incoming={false}
            />
            <ImportList
              repositoryId={repositoryId}
              title="Imported by"
              items={found.data.imported_by}
              incoming
            />
          </div>
        )}
      </div>
    </Panel>
  )
}
