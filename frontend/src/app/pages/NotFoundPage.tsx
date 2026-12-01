import { Link } from 'react-router'
import { EmptyState } from '../../components/EmptyState'
import { PageHeader } from '../../components/PageHeader'

export function NotFoundPage() {
  return (
    <>
      <PageHeader title="Page not found" />
      <EmptyState title="There is nothing at this address">
        <Link to="/" className="text-accent underline underline-offset-2">
          Back to repositories
        </Link>
      </EmptyState>
    </>
  )
}
