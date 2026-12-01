import { useInfiniteQuery } from '@tanstack/react-query'
import { type SubmitEvent, useId, useState } from 'react'
import { searchSymbols } from '../../api/explorer'
import { ErrorState } from '../../components/ErrorState'
import { LoadMore } from '../../components/LoadMore'
import { Loading } from '../../components/Loading'
import { SourceLink } from '../../components/SourceLink'
import { secondaryButton, textInput } from '../../components/styles'

export function SymbolSearch({ repositoryId, version }: { repositoryId: string; version: string }) {
  const id = useId()
  const [text, setText] = useState('')
  const [wanted, setWanted] = useState('')
  const search = useInfiniteQuery({
    queryKey: ['symbols', repositoryId, version, wanted],
    queryFn: ({ pageParam, signal }) => searchSymbols(repositoryId, wanted, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    enabled: wanted !== '',
  })
  const found = search.data?.pages.flatMap((page) => page.items) ?? []

  function submit(event: SubmitEvent) {
    event.preventDefault()
    setWanted(text.trim())
  }

  return (
    <div className="mb-4">
      <form onSubmit={submit} role="search" className="flex gap-2">
        <label htmlFor={id} className="sr-only">
          Find a name
        </label>
        <input
          id={id}
          type="search"
          value={text}
          maxLength={200}
          spellCheck={false}
          placeholder="Find a function or class"
          onChange={(event) => {
            setText(event.target.value)
            if (event.target.value === '') setWanted('')
          }}
          className={textInput}
        />
        <button type="submit" className={secondaryButton}>
          Find
        </button>
      </form>
      {wanted !== '' && (
        <div className="mt-2">
          {search.isPending ? (
            <Loading />
          ) : search.isError ? (
            <ErrorState error={search.error} onRetry={() => void search.refetch()} />
          ) : found.length === 0 ? (
            <p className="text-sm text-muted">No definition has that name.</p>
          ) : (
            <>
              <ul aria-label="Definitions found" className="max-h-60 space-y-1.5 overflow-auto">
                {found.map((item) => (
                  <li key={item.id} className="text-sm">
                    <span className="font-medium break-all">{item.qualified_name}</span>{' '}
                    <span className="text-xs text-muted">{item.kind}</span>
                    <br />
                    <SourceLink
                      repositoryId={repositoryId}
                      path={item.path}
                      start={item.line_start}
                      end={item.line_end}
                    />
                  </li>
                ))}
              </ul>
              {search.hasNextPage && (
                <LoadMore
                  loading={search.isFetchingNextPage}
                  onClick={() => void search.fetchNextPage()}
                />
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}
