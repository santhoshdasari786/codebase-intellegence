import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type SubmitEvent, useId, useState } from 'react'
import { reindexGitHub, reindexZip, type Repository } from '../../api/repositories'
import { ErrorState } from '../../components/ErrorState'
import { Panel } from '../../components/Panel'
import { secondaryButton } from '../../components/styles'

/** Index the repository again. The published version stays until the new one succeeds. */
export function UpdateRepository({ repository }: { repository: Repository }) {
  const id = useId()
  const queryClient = useQueryClient()
  const [file, setFile] = useState<File | null>(null)
  const [missing, setMissing] = useState(false)
  const upload = repository.source_type === 'zip'

  const update = useMutation({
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
      setMissing(true)
      return
    }
    update.mutate(upload ? file : null)
  }

  return (
    <Panel title="Update">
      <p className="mb-3 text-sm text-muted">
        {upload
          ? 'Send the code again to index it afresh.'
          : 'Download the latest code and index it afresh.'}{' '}
        The current version stays in use until the new one succeeds. Citations in earlier answers
        are then marked as from an earlier version.
      </p>
      <form onSubmit={submit} noValidate className="space-y-3">
        {upload && (
          <div>
            <label htmlFor={id} className="mb-1 block text-sm font-medium">
              New ZIP file
            </label>
            <input
              id={id}
              type="file"
              accept=".zip,application/zip"
              aria-invalid={missing || undefined}
              onChange={(event) => {
                setFile(event.target.files?.[0] ?? null)
                setMissing(false)
                update.reset()
              }}
              className="block w-full text-sm file:mr-3 file:rounded-md file:border file:border-line file:bg-canvas file:px-3 file:py-1.5 file:text-sm file:text-ink"
            />
            {missing && (
              <p role="alert" className="mt-1 text-sm text-danger">
                Choose a ZIP file.
              </p>
            )}
          </div>
        )}
        {update.isError && <ErrorState error={update.error} />}
        <button type="submit" disabled={update.isPending} className={secondaryButton}>
          {update.isPending ? 'Starting…' : upload ? 'Upload and re-index' : 'Re-index'}
        </button>
      </form>
    </Panel>
  )
}
