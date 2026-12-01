import { useRouteError } from 'react-router'
import { ErrorState } from '../../components/ErrorState'

/** Shown when a screen fails while rendering. */
export function RouteErrorPage() {
  const error = useRouteError()

  return (
    <ErrorState
      error={error}
      onRetry={() => {
        window.location.reload()
      }}
    />
  )
}
