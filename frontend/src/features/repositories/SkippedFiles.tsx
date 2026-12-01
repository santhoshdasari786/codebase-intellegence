import { useInfiniteQuery } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { listSkippedFiles, type SkipReason } from '../../api/repositories'
import { ErrorState } from '../../components/ErrorState'
import { Loading } from '../../components/Loading'
import { secondaryButton } from '../../components/styles'
import { SKIP_REASONS } from './labels'

interface Props {
  repositoryId: string
  /** Changes when a new version is published, so the list is read again. */
  version: string
  counts: Record<string, number>
}

export function SkippedFiles({ repositoryId, version, counts }: Props) {
  const id = useId()
  const [reason, setReason] = useState<SkipReason | null>(null)
  const present = (Object.keys(SKIP_REASONS) as SkipReason[]).filter((name) => counts[name])

  const list = useInfiniteQuery({
    queryKey: ['skipped-files', repositoryId, version, reason],
    queryFn: ({ pageParam, signal }) =>
      listSkippedFiles(repositoryId, { reason, cursor: pageParam }, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    enabled: present.length > 0,
  })
  const files = list.data?.pages.flatMap((page) => page.items) ?? []

  return (
    <section aria-labelledby={id} className="rounded-xl border border-line bg-panel p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id={id} className="text-lg font-semibold">
          Skipped files
        </h2>
        {present.length > 0 && (
          <label className="flex items-center gap-2 text-sm">
            <span className="text-muted">Reason</span>
            <select
              value={reason ?? ''}
              onChange={(event) => {
                setReason((event.target.value || null) as SkipReason | null)
              }}
              className="rounded-md border border-line bg-canvas px-2 py-1.5 text-sm"
            >
              <option value="">All reasons</option>
              {present.map((name) => (
                <option key={name} value={name}>
                  {SKIP_REASONS[name]} ({counts[name]})
                </option>
              ))}
            </select>
          </label>
        )}
      </div>

      {present.length === 0 ? (
        <p className="mt-2 text-sm text-muted">No files were skipped.</p>
      ) : list.isPending ? (
        <Loading />
      ) : list.isError && files.length === 0 ? (
        <div className="mt-3">
          <ErrorState error={list.error} onRetry={() => void list.refetch()} />
        </div>
      ) : (
        <>
          <div className="mt-3 overflow-x-auto">
            <table aria-labelledby={id} className="w-full text-left text-sm">
              <thead className="text-muted">
                <tr className="border-b border-line">
                  <th scope="col" className="py-2 pr-3 font-medium">
                    File
                  </th>
                  <th scope="col" className="py-2 font-medium">
                    Reason
                  </th>
                </tr>
              </thead>
              <tbody>
                {files.map((file) => (
                  <tr key={file.path} className="border-b border-line/60 align-top">
                    <td className="py-2 pr-3 font-mono text-xs break-all">{file.path}</td>
                    <td className="py-2 text-muted">{SKIP_REASONS[file.reason]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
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
    </section>
  )
}
