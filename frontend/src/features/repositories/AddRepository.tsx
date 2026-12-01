import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type SubmitEvent, useId, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, type Schemas } from '../../api/client'
import { addGitHubRepository, addZipRepository } from '../../api/repositories'
import { formatMegabytes } from '../../components/format'
import { primaryButton, textInput } from '../../components/styles'

type Source = 'github' | 'zip'
type Field = 'url' | 'ref' | 'file' | 'name'

interface Problem {
  message: string
  field?: Field
  repositoryId?: string
  reference?: string
}

type Submission =
  { source: 'github'; url: string; ref: string } | { source: 'zip'; file: File; name: string }

function serverProblem(error: unknown, source: Source): Problem {
  if (!(error instanceof ApiError)) return { message: 'Something went wrong.' }
  const problem: Problem = { message: error.message }
  if (error.traceId) problem.reference = error.traceId
  const repositoryId = error.details['repository_id']
  if (typeof repositoryId === 'string') {
    problem.repositoryId = repositoryId
    return problem
  }
  const field = error.details['field']
  if (field === 'url' || field === 'ref' || field === 'file' || field === 'name') {
    problem.field = field
  } else if (source === 'zip') {
    // Archive and size errors are about the chosen file.
    problem.field = 'file'
  }
  return problem
}

interface Props {
  limits: Schemas['Limits'] | undefined
  /** The repository deleted last, so its "added" message can be withdrawn. */
  deletedId: string | null
}

export function AddRepository({ limits, deletedId }: Props) {
  const id = useId()
  const queryClient = useQueryClient()
  const [source, setSource] = useState<Source>('github')
  const [url, setUrl] = useState('')
  const [ref, setRef] = useState('')
  const [name, setName] = useState('')
  const [file, setFile] = useState<File | null>(null)
  // Changing the key empties the file input, which React cannot set directly.
  const [fileKey, setFileKey] = useState(0)
  const [localProblem, setLocalProblem] = useState<Problem | null>(null)

  const add = useMutation({
    mutationFn: (submission: Submission) =>
      submission.source === 'github'
        ? addGitHubRepository(submission.url, submission.ref || null)
        : addZipRepository(submission.file, submission.name),
    onSuccess: async () => {
      setUrl('')
      setRef('')
      setName('')
      setFile(null)
      setFileKey((key) => key + 1)
      await queryClient.invalidateQueries({ queryKey: ['repositories'] })
    },
  })

  const problem = localProblem ?? (add.isError ? serverProblem(add.error, source) : null)
  const errorId = `${id}-error`
  const describe = (field: Field, helpId?: string) => {
    const ids = [helpId, problem?.field === field ? errorId : undefined].filter(Boolean)
    return {
      'aria-invalid': problem?.field === field || undefined,
      'aria-describedby': ids.length > 0 ? ids.join(' ') : undefined,
    }
  }

  function clearProblem() {
    setLocalProblem(null)
    add.reset()
  }

  function submit(event: SubmitEvent) {
    event.preventDefault()
    if (add.isPending) return
    clearProblem()
    if (source === 'github') {
      if (!url.trim()) {
        setLocalProblem({ message: 'Enter a repository link.', field: 'url' })
        return
      }
      add.mutate({ source, url: url.trim(), ref: ref.trim() })
      return
    }
    if (!file) {
      setLocalProblem({ message: 'Choose a ZIP file.', field: 'file' })
      return
    }
    if (limits && file.size > limits.max_zip_bytes) {
      const message = `This file is ${formatMegabytes(file.size)}. The limit is ${formatMegabytes(limits.max_zip_bytes)}.`
      setLocalProblem({ message, field: 'file' })
      return
    }
    add.mutate({ source, file, name: name.trim() })
  }

  return (
    <section aria-labelledby={`${id}-title`} className="rounded-xl border border-line bg-panel p-5">
      <h2 id={`${id}-title`} className="text-lg font-semibold">
        Add a repository
      </h2>

      <form onSubmit={submit} noValidate className="mt-4 space-y-4">
        <fieldset>
          <legend className="sr-only">Source</legend>
          <div className="grid grid-cols-2 gap-1 rounded-lg bg-canvas p-1">
            {(
              [
                ['github', 'GitHub link'],
                ['zip', 'ZIP file'],
              ] as const
            ).map(([value, label]) => (
              <label
                key={value}
                className="cursor-pointer rounded-md px-3 py-1.5 text-center text-sm text-muted has-checked:bg-accent-soft has-checked:font-medium has-checked:text-ink has-focus-visible:outline-2 has-focus-visible:outline-accent"
              >
                <input
                  type="radio"
                  name={`${id}-source`}
                  value={value}
                  checked={source === value}
                  onChange={() => {
                    setSource(value)
                    setFile(null)
                    clearProblem()
                  }}
                  className="sr-only"
                />
                {label}
              </label>
            ))}
          </div>
        </fieldset>

        {source === 'github' ? (
          <>
            <div>
              <label htmlFor={`${id}-url`} className="mb-1 block text-sm font-medium">
                Repository link
              </label>
              <input
                id={`${id}-url`}
                type="text"
                inputMode="url"
                autoComplete="off"
                spellCheck={false}
                placeholder="https://github.com/owner/repository"
                value={url}
                onChange={(event) => {
                  setUrl(event.target.value)
                }}
                className={textInput}
                {...describe('url', `${id}-url-help`)}
              />
              <p id={`${id}-url-help`} className="mt-1 text-xs text-muted">
                Public repositories only. Use a ZIP file for private code.
              </p>
            </div>
            <div>
              <label htmlFor={`${id}-ref`} className="mb-1 block text-sm font-medium">
                Branch or tag <span className="font-normal text-muted">(optional)</span>
              </label>
              <input
                id={`${id}-ref`}
                type="text"
                autoComplete="off"
                spellCheck={false}
                value={ref}
                onChange={(event) => {
                  setRef(event.target.value)
                }}
                className={textInput}
                {...describe('ref')}
              />
            </div>
          </>
        ) : (
          <>
            <div>
              <label htmlFor={`${id}-file`} className="mb-1 block text-sm font-medium">
                ZIP file
              </label>
              <input
                key={fileKey}
                id={`${id}-file`}
                type="file"
                accept=".zip,application/zip"
                onChange={(event) => {
                  setFile(event.target.files?.[0] ?? null)
                  clearProblem()
                }}
                className="block w-full text-sm file:mr-3 file:rounded-md file:border file:border-line file:bg-canvas file:px-3 file:py-1.5 file:text-sm file:text-ink"
                {...describe('file', `${id}-file-help`)}
              />
              <p id={`${id}-file-help`} className="mt-1 text-xs text-muted">
                {limits ? `Up to ${formatMegabytes(limits.max_zip_bytes)}.` : 'A .zip archive.'}
              </p>
            </div>
            <div>
              <label htmlFor={`${id}-name`} className="mb-1 block text-sm font-medium">
                Name <span className="font-normal text-muted">(optional)</span>
              </label>
              <input
                id={`${id}-name`}
                type="text"
                maxLength={200}
                autoComplete="off"
                value={name}
                onChange={(event) => {
                  setName(event.target.value)
                }}
                className={textInput}
                {...describe('name', `${id}-name-help`)}
              />
              <p id={`${id}-name-help`} className="mt-1 text-xs text-muted">
                Defaults to the file name.
              </p>
            </div>
          </>
        )}

        {problem && (
          <div role="alert" className="rounded-md border border-danger/40 px-3 py-2 text-sm">
            <p id={errorId} className="break-words text-danger">
              {problem.message}
            </p>
            {problem.repositoryId && (
              <Link
                to={`/repositories/${problem.repositoryId}`}
                className="mt-1 inline-block text-accent underline underline-offset-2"
              >
                Open the existing repository
              </Link>
            )}
            {problem.reference && (
              <p className="mt-1 text-xs break-all text-muted">Reference: {problem.reference}</p>
            )}
          </div>
        )}

        <button type="submit" disabled={add.isPending} className={`${primaryButton} w-full`}>
          {add.isPending ? 'Adding…' : 'Add repository'}
        </button>
        <p role="status" className="text-sm break-words text-success empty:sr-only">
          {add.isSuccess && add.data.id !== deletedId ? `Added ${add.data.name}.` : ''}
        </p>
      </form>

      <div className="mt-4 border-t border-line pt-4 text-xs leading-relaxed text-muted">
        <p className="font-medium text-ink">Before you add code</p>
        <p className="mt-1">
          Code you add is sent to external AI services to build search data and answer questions.
          Secrets are removed first using pattern rules, which can miss unusual secrets.
        </p>
      </div>
    </section>
  )
}
