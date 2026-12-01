import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { ApiError } from '../../api/client'
import {
  deleteRepository,
  isIndexing,
  listRepositories,
  type Repository,
} from '../../api/repositories'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { Loading } from '../../components/Loading'
import { secondaryButton } from '../../components/styles'
import { DeleteDialog } from './DeleteDialog'
import { POLL_MILLISECONDS } from './labels'
import { RepositoryCard } from './RepositoryCard'

async function remove(repository: Repository): Promise<Repository> {
  try {
    await deleteRepository(repository.id)
  } catch (error) {
    // Already gone is what was asked for.
    if (!(error instanceof ApiError && error.code === 'not_found')) throw error
  }
  return repository
}

export function RepositoryList({ onDeleted }: { onDeleted: (id: string) => void }) {
  const queryClient = useQueryClient()
  const heading = useRef<HTMLHeadingElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const [target, setTarget] = useState<Repository | null>(null)

  const list = useInfiniteQuery({
    queryKey: ['repositories'],
    queryFn: ({ pageParam, signal }) => listRepositories(pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    // States change while something is being indexed.
    refetchInterval: (query) =>
      query.state.data?.pages.some((page) => page.items.some(isIndexing))
        ? POLL_MILLISECONDS
        : false,
  })

  const deletion = useMutation({
    mutationFn: remove,
    onSuccess: async (deleted) => {
      // The dialog must be gone before anything outside it can take focus.
      flushSync(() => {
        setTarget(null)
      })
      heading.current?.focus()
      onDeleted(deleted.id)
      await queryClient.invalidateQueries({ queryKey: ['repositories'] })
    },
  })

  const repositories = list.data?.pages.flatMap((page) => page.items) ?? []

  return (
    <section aria-labelledby="repositories-title">
      <h2
        id="repositories-title"
        ref={heading}
        tabIndex={-1}
        className="mb-3 text-lg font-semibold"
      >
        Your repositories
      </h2>
      <p role="status" className="mb-3 text-sm break-words text-success empty:sr-only">
        {deletion.isSuccess ? `Deleted ${deletion.data.name}.` : ''}
      </p>

      {list.isPending ? (
        <Loading />
      ) : list.isError && repositories.length === 0 ? (
        <ErrorState error={list.error} onRetry={() => void list.refetch()} />
      ) : repositories.length === 0 ? (
        <EmptyState title="No repositories yet">
          Add one with a GitHub link or a ZIP file.
        </EmptyState>
      ) : (
        <>
          <ul className="space-y-3">
            {repositories.map((repository) => (
              <RepositoryCard
                key={repository.id}
                repository={repository}
                onDelete={(button) => {
                  trigger.current = button
                  deletion.reset()
                  setTarget(repository)
                }}
              />
            ))}
          </ul>
          {list.isError && (
            <div className="mt-3">
              <ErrorState error={list.error} onRetry={() => void list.fetchNextPage()} />
            </div>
          )}
          {list.hasNextPage && !list.isError && (
            <button
              type="button"
              onClick={() => void list.fetchNextPage()}
              disabled={list.isFetchingNextPage}
              className={`${secondaryButton} mt-4`}
            >
              {list.isFetchingNextPage ? 'Loading…' : 'Load more'}
            </button>
          )}
        </>
      )}

      {target && (
        <DeleteDialog
          name={target.name}
          pending={deletion.isPending}
          error={deletion.error}
          onCancel={() => {
            setTarget(null)
            trigger.current?.focus()
          }}
          onConfirm={() => {
            deletion.mutate(target)
          }}
        />
      )}
    </section>
  )
}
