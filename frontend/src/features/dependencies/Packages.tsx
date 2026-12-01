import { keepPreviousData, useInfiniteQuery } from '@tanstack/react-query'
import { useDeferredValue, useId, useState } from 'react'
import { type Dependency, listDependencies, listDependencyFiles } from '../../api/explorer'
import { ErrorState } from '../../components/ErrorState'
import { LoadMore } from '../../components/LoadMore'
import { Loading } from '../../components/Loading'
import { Panel } from '../../components/Panel'
import { SourceLink } from '../../components/SourceLink'
import { textInput } from '../../components/styles'

const SCOPES: Dependency['scope'][] = ['runtime', 'development', 'optional', 'peer']
const cell = 'py-2 pr-3 align-top'

function UsedBy({ repositoryId, dependency }: { repositoryId: string; dependency: Dependency }) {
  const list = useInfiniteQuery({
    queryKey: ['dependency-files', repositoryId, dependency.id],
    queryFn: ({ pageParam, signal }) =>
      listDependencyFiles(repositoryId, dependency.id, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })
  const found = list.data?.pages.flatMap((page) => page.items) ?? []
  if (list.isError) return <ErrorState error={list.error} onRetry={() => void list.refetch()} />
  if (list.isPending) return <Loading />
  if (found.length === 0) {
    return <p className="text-muted">No import of it could be matched.</p>
  }
  return (
    <>
      <ul aria-label={`Files that import ${dependency.name}`} className="space-y-1">
        {found.map((item) => (
          <li key={`${item.file_id}:${item.line_start}`}>
            <SourceLink
              repositoryId={repositoryId}
              path={item.path}
              start={item.line_start}
              end={item.line_end}
            />
          </li>
        ))}
      </ul>
      {list.hasNextPage && (
        <LoadMore loading={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()} />
      )}
    </>
  )
}

function Row({ repositoryId, dependency }: { repositoryId: string; dependency: Dependency }) {
  const id = useId()
  const [open, setOpen] = useState(false)
  return (
    <>
      <tr className="border-b border-line/60">
        <td className={`${cell} font-medium break-all`}>
          {dependency.name}{' '}
          <span className="text-xs font-normal text-muted">{dependency.ecosystem}</span>
        </td>
        <td className={`${cell} font-mono text-xs break-all`}>{dependency.constraint ?? '–'}</td>
        <td className={cell}>{dependency.scope}</td>
        <td className={cell}>
          <SourceLink
            repositoryId={repositoryId}
            path={dependency.manifest_path}
            start={dependency.line_start}
            end={dependency.line_end}
          />
        </td>
        <td className={cell}>
          <button
            type="button"
            aria-label={`Files using ${dependency.name}`}
            aria-expanded={open}
            aria-controls={open ? id : undefined}
            onClick={() => {
              setOpen((value) => !value)
            }}
            className="text-accent underline underline-offset-2"
          >
            {open ? 'Hide' : 'Show'}
          </button>
        </td>
      </tr>
      {open && (
        <tr id={id} className="border-b border-line/60 bg-canvas">
          <td colSpan={5} className="px-3 py-2 text-sm">
            <UsedBy repositoryId={repositoryId} dependency={dependency} />
          </td>
        </tr>
      )}
    </>
  )
}

export function Packages({ repositoryId, version }: { repositoryId: string; version: string }) {
  const id = useId()
  const [text, setText] = useState('')
  const [scope, setScope] = useState('')
  const q = useDeferredValue(text.trim())
  const list = useInfiniteQuery({
    queryKey: ['dependencies', repositoryId, version, q, scope],
    queryFn: ({ pageParam, signal }) =>
      listDependencies(repositoryId, { q, scope, cursor: pageParam }, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
  })
  const found = list.data?.pages.flatMap((page) => page.items) ?? []
  const filtered = q !== '' || scope !== ''

  return (
    <Panel title="Packages">
      {(found.length > 0 || filtered) && (
        <div className="mb-3 flex flex-wrap gap-3">
          <label className="grow text-sm" htmlFor={`${id}-name`}>
            <span className="mb-1 block font-medium">Name</span>
            <input
              id={`${id}-name`}
              type="search"
              value={text}
              maxLength={200}
              spellCheck={false}
              onChange={(event) => {
                setText(event.target.value)
              }}
              className={textInput}
            />
          </label>
          <label className="text-sm" htmlFor={`${id}-scope`}>
            <span className="mb-1 block font-medium">Scope</span>
            <select
              id={`${id}-scope`}
              value={scope}
              onChange={(event) => {
                setScope(event.target.value)
              }}
              className={textInput}
            >
              <option value="">All</option>
              {SCOPES.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </label>
        </div>
      )}
      {list.isError && found.length === 0 ? (
        <ErrorState error={list.error} onRetry={() => void list.refetch()} />
      ) : list.isPending ? (
        <Loading />
      ) : found.length === 0 ? (
        <p className="text-sm text-muted">
          {filtered ? 'No packages match these filters.' : 'No declared packages were found.'}
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table aria-label="Packages" className="w-full min-w-2xl text-left text-sm">
            <thead className="text-muted">
              <tr className="border-b border-line">
                {['Package', 'Constraint', 'Scope', 'Declared in', 'Used by'].map((name) => (
                  <th key={name} scope="col" className={`${cell} font-medium`}>
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {found.map((dependency) => (
                <Row key={dependency.id} repositoryId={repositoryId} dependency={dependency} />
              ))}
            </tbody>
          </table>
        </div>
      )}
      {list.hasNextPage && (
        <LoadMore loading={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()} />
      )}
    </Panel>
  )
}
