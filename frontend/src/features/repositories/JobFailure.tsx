import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type SubmitEvent, useId, useState } from 'react'
import { reindexGitHub, reindexZip, type Repository } from '../../api/repositories'
import { ErrorState } from '../../components/ErrorState'
import { primaryButton } from '../../components/styles'
import { SKIP_REASONS, STAGES } from './labels'

/** Why the last run failed, and the way to try again. */
export function JobFailure({ repository }: { repository: Repository }) {
  const id = useId()
  const queryClient = useQueryClient()
  const [file, setFile] = useState<File | null>(null)
  const [missingFile, setMissingFile] = useState(false)
  const job = repository.latest_job
  const error = job?.error
  const upload = repository.source_type === 'zip'

  const retry = useMutation({
    mutationFn: (chosen: File | null) =>
      chosen ? reindexZip(repository.id, chosen) : reindexGitHub(repository.id),
    onSuccess: async (queued) => {
      queryClient.setQueryData(['repository', repository.id], queued)
      await queryClient.invalidateQueries({ queryKey: ['repositories'] })
    },
  })

  function submit(event: SubmitEvent) {
    event.preventDefault()
    if (upload && !file) {
      setMissingFile(true)
      return
    }
    retry.mutate(upload ? file : null)
  }

  const skipped = Object.entries(SKIP_REASONS).flatMap(([reason, label]) => {
    const count = error?.details?.[reason]
    return typeof count === 'number' ? [`${label}: ${count}`] : []
  })

  return (
    <section aria-labelledby={id} className="rounded-xl border border-danger/40 bg-panel p-5">
      <h2 id={id} className="text-lg font-semibold text-danger">
        {repository.current ? 'The last indexing run failed' : 'Indexing failed'}
      </h2>
      {repository.current && <p className="mt-1 text-sm">The earlier version is still in use.</p>}
      <p className="mt-2 break-words">{error?.message ?? 'The run was cancelled.'}</p>
      {skipped.length > 0 && (
        <ul className="mt-2 list-disc pl-5 text-sm text-muted">
          {skipped.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      )}
      <p className="mt-2 text-sm text-muted">
        {job?.stage && `Stopped while: ${STAGES[job.stage]}. `}
        {error && (
          <span className="break-all">
            Reference: <code>{error.trace_id}</code>
          </span>
        )}
      </p>

      <form onSubmit={submit} noValidate className="mt-4 space-y-3">
        {upload && (
          <div>
            <label htmlFor={`${id}-file`} className="mb-1 block text-sm font-medium">
              ZIP file
            </label>
            <input
              id={`${id}-file`}
              type="file"
              accept=".zip,application/zip"
              onChange={(event) => {
                setFile(event.target.files?.[0] ?? null)
                setMissingFile(false)
                retry.reset()
              }}
              aria-invalid={missingFile || undefined}
              aria-describedby={`${id}-help`}
              className="block w-full text-sm file:mr-3 file:rounded-md file:border file:border-line file:bg-canvas file:px-3 file:py-1.5 file:text-sm file:text-ink"
            />
            <p id={`${id}-help`} className="mt-1 text-xs text-muted">
              Uploaded files are removed after each run, so send it again.
            </p>
            {missingFile && (
              <p role="alert" className="mt-1 text-sm text-danger">
                Choose a ZIP file.
              </p>
            )}
          </div>
        )}
        {retry.isError && <ErrorState error={retry.error} />}
        <button type="submit" disabled={retry.isPending} className={primaryButton}>
          {retry.isPending ? 'Starting…' : upload ? 'Upload and try again' : 'Try again'}
        </button>
      </form>
    </section>
  )
}
