import { secondaryButton } from './styles'

export function LoadMore({ loading, onClick }: { loading: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={loading}
      className={`${secondaryButton} mt-4`}
    >
      {loading ? 'Loading…' : 'Load more'}
    </button>
  )
}
