import { keepPreviousData, useInfiniteQuery } from '@tanstack/react-query'
import { useDeferredValue, useId, useState } from 'react'
import { Link } from 'react-router'
import { type Endpoint, listEndpoints } from '../../api/explorer'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { LoadMore } from '../../components/LoadMore'
import { Loading } from '../../components/Loading'
import { Panel } from '../../components/Panel'
import { SourceLink } from '../../components/SourceLink'
import { textInput } from '../../components/styles'
import type { AskAbout } from '../chat/askAbout'
import { useReadyRepository } from '../repositories/useReadyRepository'

const METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS', 'ANY']
const cell = 'py-2 pr-3 align-top'

function ask(endpoint: Endpoint): AskAbout {
  const label = `${endpoint.method} ${endpoint.path}`
  return { endpointId: endpoint.id, label, question: `How is \`${label}\` handled?` }
}

export function Endpoints() {
  const repository = useReadyRepository()
  const id = useId()
  const [text, setText] = useState('')
  const [method, setMethod] = useState('')
  const q = useDeferredValue(text.trim())
  const list = useInfiniteQuery({
    queryKey: ['endpoints', repository.id, repository.current.indexed_at, q, method],
    queryFn: ({ pageParam, signal }) =>
      listEndpoints(repository.id, { q, method, cursor: pageParam }, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    // The table stays while a new filter loads.
    placeholderData: keepPreviousData,
  })
  const found = list.data?.pages.flatMap((page) => page.items) ?? []
  const frameworks = list.data?.pages[0]?.supported_frameworks ?? []
  const filtered = q !== '' || method !== ''

  if (list.data && found.length === 0 && !filtered) {
    return (
      <EmptyState title="No endpoints were found.">
        Endpoints are detected for {frameworks.join(', ')}.
      </EmptyState>
    )
  }

  return (
    <Panel title="Endpoints">
      <div className="mb-3 flex flex-wrap gap-3">
        <label className="grow text-sm" htmlFor={`${id}-path`}>
          <span className="mb-1 block font-medium">Path</span>
          <input
            id={`${id}-path`}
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
        <label className="text-sm" htmlFor={`${id}-method`}>
          <span className="mb-1 block font-medium">Method</span>
          <select
            id={`${id}-method`}
            value={method}
            onChange={(event) => {
              setMethod(event.target.value)
            }}
            className={textInput}
          >
            <option value="">All</option>
            {METHODS.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
      </div>
      {list.isError && found.length === 0 ? (
        <ErrorState error={list.error} onRetry={() => void list.refetch()} />
      ) : list.isPending ? (
        <Loading />
      ) : found.length === 0 ? (
        <p className="text-sm text-muted">No endpoints match these filters.</p>
      ) : (
        <div className="overflow-x-auto">
          <table aria-label="Endpoints" className="w-full min-w-2xl text-left text-sm">
            <thead className="text-muted">
              <tr className="border-b border-line">
                {['Method', 'Path', 'Handler', 'Source', 'Ask'].map((name) => (
                  <th key={name} scope="col" className={`${cell} font-medium`}>
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {found.map((endpoint) => (
                <tr key={endpoint.id} className="border-b border-line/60">
                  <td className={`${cell} font-mono text-xs font-semibold`}>{endpoint.method}</td>
                  <td className={`${cell} font-mono text-xs break-all`}>
                    {endpoint.path}
                    {!endpoint.resolved && (
                      <span className="ml-2 rounded bg-warning-soft px-1.5 font-sans text-warning">
                        Unresolved
                      </span>
                    )}
                  </td>
                  <td className={`${cell} font-mono text-xs break-all`}>
                    {endpoint.handler ?? '–'}
                  </td>
                  <td className={cell}>
                    <SourceLink
                      repositoryId={repository.id}
                      path={endpoint.file_path}
                      start={endpoint.line_start}
                      end={endpoint.line_end}
                    />
                  </td>
                  <td className={cell}>
                    <Link
                      to={`/repositories/${repository.id}/chat`}
                      state={ask(endpoint)}
                      aria-label={`Ask about ${endpoint.method} ${endpoint.path}`}
                      className="text-accent underline underline-offset-2"
                    >
                      Ask
                    </Link>
                  </td>
                </tr>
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
