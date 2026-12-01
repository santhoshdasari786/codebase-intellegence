import { ApiError } from '../api/client'

interface Props {
  error: unknown
  onRetry?: () => void
}

export function ErrorState({ error, onRetry }: Props) {
  // Only messages written for people are shown; other errors get a general sentence.
  const message = error instanceof ApiError ? error.message : 'Something went wrong.'
  const reference = error instanceof ApiError ? error.traceId : undefined

  return (
    <div role="alert" className="rounded-xl border border-danger/40 bg-panel px-6 py-5">
      <p className="font-medium text-danger">{message}</p>
      {reference && (
        <p className="mt-1 text-sm break-all text-muted">
          Reference: <code>{reference}</code>
        </p>
      )}
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 rounded-md bg-accent px-3 py-1.5 text-sm font-medium text-on-accent hover:opacity-90"
        >
          Try again
        </button>
      )}
    </div>
  )
}
